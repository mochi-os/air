# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built rocket or pod back against its facts (facts.json), by its
# shape alone, since a painted build keeps only one material. The rocket:
# its length and its joints' stations, its width folded, its fins' count and
# reach open, its centre of gravity. The pod: its length and width, its lugs'
# spacing and form, its tubes' count, bore and that each runs through open,
# and a loaded rocket's place in each. For both, where the points file puts
# everything it names, and on a painted build that every face finds its own
# paint in the atlas. Every cited size is measured or listed in EXEMPT with
# the reason, so a new fact cannot go unchecked. Exits non-zero on a miss past
# its tolerance.
#
# usage: python3 -I check.py KIND MODEL.glb POINTS.json   (KIND: hydra70, apkws, lau61, lau131, lau68, zuni or lau10)
import io, json, math, struct, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "verify"), str(HERE.parent)]
import layout as plan  # noqa: E402
import model as verify  # noqa: E402
from islands import doubled  # noqa: E402
from layout import value  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
INCH = 0.0254
# Where every source and photo has been tried and none shows a value, it is
# guessed (user, 2026-12-07): every facts.json text saying so (verify's GUESS
# words) is listed here with how many guesses it holds, what was guessed and
# why no source served, or test_check fails; a text that gains a guess fails
# again until its entry says what the new one is
GUESSES = {
	"layout.hydra70.exit.where": (2, "the nozzle inside its mouth: the manual's section stretches its heights, and no photo looks into a fired or unsealed one; the flutes' cant from the spin they give, and how deep the foil is pressed into them, which one photo's shading can't tell"),
	"layout.hydra70.fins.where": (1, "the fins' thickness and where round the rocket they sit: every photo found shows them folded under their tape"),
	"layout.hydra70.open.where": (1, "how far the fins turn: no photo of a rocket with its fins out was found, only the manual's drawing"),
	"layout.hydra70.stencils.where": (1, "the motor's third line, its head's two, and the lot numbers and dates: too blurred to read in the one photo of them"),
	"layout.hydra70.surfaces.where": (1, "how each finish shines, as numbers: the photos show which is the sharper light, and nothing gives its level"),
	"layout.hydra70.wear.where": (1, "the paint's mottle and grain and the lettering's fading, as the bombs': the photos' light varies more across one round than the mottle does"),
	"layout.lau61.arms.where": (1, "how far the contact arms stand off the bulkhead: the photo sees them face on, which gives no height"),
	"layout.lau61.detents.where": (1, "how deep in the tube the sprung strip lies: seen only face on"),
	"layout.lau61.fittings.where": (1, "how far the rivets and screws stand proud: seen only face on"),
	"layout.lau61.gravity.where": (1, "the empty pod's centre of gravity: no source found gives the C/A's, so the G/A's share of its length"),
	"layout.lau61.lettering.where": (1, "the plates' small lines: too small to read in the photos"),
	"layout.lau61.lugsink.where": (1, "how far the lugs' legs run under their plates: hidden inside the pod, so no photo can show it"),
	"layout.lau61.slots.where": (2, "the bayonet slots' depth, seen only at an angle, and the front ring's, which no photo sees close"),
	"layout.lau61.stencils.where": (1, "the last two stencil lines' digits: not legible in the one photo of them"),
	"layout.lau61.bumps.where": (1, "the coating's bumps' depth, as the bombs': a height can't be read off one photo's shading without knowing its light"),
	"layout.lau61.surfaces.where": (1, "how each finish shines, as numbers: the photos show which is the sharper light, and nothing gives its level"),
	"layout.lau61.wear.where": (2, "how dark the plates' sealer and the aft bulkhead's dirt are and how heavy the plates' rust stains, off one photo each; the coating's mottle and grain and the stencils' fading, as the bombs'"),
	"layout.apkws.wings.where": (1, "the folded wings' depth, thickness and rake: no photo sees one out of its slot closer than the briefing's small pictures"),
	"layout.apkws.lines.where": (1, "the small cover's bearing round the body: one photo sees it, on a rocket turned as it was held"),
	"layout.apkws.surfaces.where": (1, "how each finish shines, as numbers: the photos show which is the sharper light, and nothing gives its level"),
	"layout.apkws.stencils.where": (1, "the words on the bright ring: too small to read in any photo"),
	"layout.lau131.slots.where": (1, "the bayonet slots' depth: the photos show a floor, not how far in"),
	"layout.lau131.faces.where": (1, "how far inside its ring the front bulkhead stands: the loaded rockets hide it"),
	"layout.lau131.tubes.where": (1, "the order the tubes fire in: no number is painted on this launcher, and no source found lists it"),
	"layout.lau131.lugsink.where": (1, "how far the lugs' legs run under their plates: hidden inside the pod, so no photo can show it"),
	"layout.lau131.fittings.where": (1, "how far the rivets and screws stand proud: seen only face on"),
	"layout.lau131.arms.where": (1, "how far the contact arms stand off the bulkhead: seen only face on"),
	"layout.lau131.detents.where": (1, "how deep in the tube the sprung strip lies: seen only face on"),
	"layout.lau131.gravity.where": (1, "the empty pod's centre of gravity: no source found gives it"),
	"layout.lau131.surfaces.where": (1, "how each finish shines, as numbers: the photos show which is the sharper light, and nothing gives its level"),
	"layout.lau131.marks.where": (1, "the maker's tag's line: too blurred to read in the one photo of it"),
	"layout.lau131.wear.where": (2, "the skin's scuffs, the stencils' fading and the aft bulkhead's dirt, as the LAU-61's"),
	"layout.lau68.plates.where": (1, "the left side's label: no photo found shows that side"),
	"layout.lau68.lettering.where": (1, "the lines of the label across the top: seen only along its face"),
	"layout.lau68.marks.where": (1, "the maker's tag's line: the one legible is a lot number, on a LAU-68D/A"),
	"layout.lau68.surfaces.where": (1, "how each finish shines, as numbers: the photos show which is the sharper light, and nothing gives its level"),
	"layout.lau68.stencils.where": (1, "the left side's stencils: no photo found shows that side"),
	"layout.lau68.bumps.where": (1, "the coating's bumps' depth: a height can't be read off one photo's shading without knowing its light"),
	"layout.lau68.wear.where": (1, "the coating's mottle and grain and the lettering's fading, as the LAU-131's"),
	"layout.zuni.yellow.where": (1, "how wide the warhead's yellow band is: the manual says narrow, and the loaded rockets photographed carry smoke warheads"),
	"layout.zuni.head.where": (1, "where the detent's groove and the contact band lie on the motor's front end: the launcher hides them on a loaded rocket, and the one photo is of the older motor"),
	"layout.zuni.band.where": (1, "where along the motor its brown band lies: inside the launcher on every rocket photographed"),
	"layout.zuni.exit.where": (1, "how far the mouth's flutes are canted: the manual's one oblique drawing, no photo of a Mk 71's nozzle being found"),
	"layout.zuni.gravity.where": (1, "the centre of gravity: no source found gives it for any warhead"),
	"layout.zuni.finishes.where": (1, "the closure's colour: seen only in the manual's drawings"),
	"layout.zuni.surfaces.where": (1, "how each finish shines, as numbers: the photos show which is the sharper light, and nothing gives its level"),
	"layout.zuni.stencils.where": (1, "the warhead's and motor's wording: no photo of either type's own was found"),
	"layout.zuni.wear.where": (1, "the paint's mottle and grain and the lettering's fading, as the Hydra 70's"),
	"layout.lau10.edge.where": (1, "how round the skin's end edges are: finer than the photos show"),
	"layout.lau10.slots.where": (1, "the bayonet slots' depth: seen only at an angle"),
	"layout.lau10.faces.where": (1, "how far inside the rings the bulkheads stand: the one photo of the aft face is too blurred, and the handbook sees both face on"),
	"layout.lau10.tubes.where": (1, "the order the tubes fire in: the handbook tells of the sequence and never lists it"),
	"layout.lau10.lugsink.where": (1, "how far the lugs' legs run under their plates: hidden inside the pod, so no photo can show it"),
	"layout.lau10.fittings.where": (1, "how far the screws stand proud: seen only face on"),
	"layout.lau10.latches.where": (1, "how far the detent-lift arms stand proud: the handbook sees them face on, which gives no height"),
	"layout.lau10.gravity.where": (1, "the empty pod's centre of gravity: no source found gives it"),
	"layout.lau10.finishes.where": (1, "the front face's, the fittings' and the plates' colours: no colour photo of a front face was found"),
	"layout.lau10.surfaces.where": (1, "how each finish shines, as numbers: the photos show which is the sharper light, and nothing gives its level"),
	"layout.lau10.stencils.where": (1, "the stencils' last digits, not legible in the one photo of them"),
	"layout.lau10.lettering.where": (1, "the data plate's lines: too small to read in any photo"),
	"layout.lau10.marks.where": (1, "the words on the aft face's dark label: too blurred to read in the one photo of it"),
	"layout.lau10.wear.where": (1, "the paint's mottle and grain, the lettering's fading and the aft face's dirt, as the LAU-61's"),
}

EXEMPT = {
	"hydra70.weight": "a weight, not a shape: the jet's store catalogue takes it, and the pod's centre of gravity is worked from it",
	"apkws.weight": "a weight, not a shape: the jet's store catalogue takes it",
	"lau131.weight": "a weight, not a shape: the jet's store catalogue takes it, and the origin's place is worked from it",
	"lau68.weight": "a weight, not a shape: the jet's store catalogue takes it, and the origin's place is worked from it",
	"lau61.weight": "a weight, not a shape: the jet's store catalogue takes it, and the origin's place is worked from it",
	"zuni.weight": "a weight, not a shape: the jet's store catalogue takes it, and the pod's centre of gravity is worked from it",
	"lau10.weight": "a weight, not a shape: the jet's store catalogue takes it, and the origin's place is worked from it",
	"lau61.lug.corner": "the lug's corner radius: part of the outline ../bombs/test_build.py holds to the same drawing",
	"lau61.lug.draft": "the lug's draft angle: part of the outline ../bombs/test_build.py holds to the same drawing",
	"lau61.lug.flare": "the lug's flare angle: part of the outline ../bombs/test_build.py holds to the same drawing",
	"lau61.lug.crown": "the crown's rounding: half the bail's measured width (lug.blade)",
}


def leaves(table, path):
	# the cited sizes under a table, by their paths
	out = {}
	for key, entry in table.items():
		if isinstance(entry, dict):
			out.update({f"{path}.{key}": entry["value"]} if "value" in entry else leaves(entry, f"{path}.{key}"))
	return out


def loops(section, reach=2e-5):
	# A cut's closed outlines, each as its points: segments joined where their
	# ends meet, which is where they share a cell of one of four grids `reach`
	# metres across, each half a cell off the others
	ends = section.reshape(-1, 3)
	owner = list(range(len(ends)))

	def root(i):
		while owner[i] != i:
			owner[i] = owner[owner[i]]
			i = owner[i]
		return i

	for i in range(0, len(ends), 2):
		owner[root(i + 1)] = root(i)
	for shift in ((0, 0), (0, 0.5), (0.5, 0), (0.5, 0.5)):
		cells = {}
		for i, cell in enumerate(map(tuple, np.floor(ends[:, 1:] / reach + shift).astype(int).tolist())):
			owner[root(i)] = root(cells.setdefault(cell, i))
	groups = {}
	for i in range(len(ends)):
		groups.setdefault(root(i), []).append(i)
	return [ends[g] for g in groups.values()]


def bores(tris, x, size):
	# The round outlines of about a tube's radius (`size`, inches) in a cut
	# across the pod at `x` (metres): each one's centre and the least and
	# median distance of its wall from it
	out = []
	for loop in loops(verify.cut(tris, (x, 0, 0), (1, 0, 0))):
		flat = np.unique(np.round(loop[:, 1:], 6), axis=0)
		centre = (flat.min(0) + flat.max(0)) / 2
		off = np.linalg.norm(flat - centre, axis=1)
		if 0.7 * size * INCH < np.median(off) < 1.45 * size * INCH and np.ptp(off) < 0.1 * INCH:
			out.append((centre, off.min(), float(np.median(off))))
	return out


def crossings(tris, line, low, high):
	# How many triangles a line along the axis at `line` (up, right) meets
	# between two stations' places
	a, b, c = (tris[:, i, 1:] - line for i in range(3))
	turn = lambda p, q: p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]
	u, v, w = turn(b, c), turn(c, a), turn(a, b)
	total = u + v + w
	hit = (np.abs(total) > 1e-14) & (((u >= 0) & (v >= 0) & (w >= 0)) | ((u <= 0) & (v <= 0) & (w <= 0)))
	x = (u[hit] * tris[hit, 0, 0] + v[hit] * tris[hit, 1, 0] + w[hit] * tris[hit, 2, 0]) / total[hit]
	return int(((x > low) & (x < high)).sum())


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
	corners = np.concatenate([np.concatenate([t, uv], -1) for parts, uvs in zip(sheet.model.meshes, sheet.model.uvs) for (t, _), uv in zip(parts, uvs)])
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


def cited(kind):
	# A kind's cited sizes; every pod hangs by the one lug
	return {"lug": FACTS["lau61"]["lug"], **FACTS[kind]} if "lugs" in FACTS[kind] else FACTS[kind]


class Sheet:
	# The measurements of one model, as they are taken
	def __init__(self, kind, glb, points):
		self.kind, self.rows = kind, []
		self.model, self.document = verify.Model(glb), json.loads(Path(points).read_text())
		self.points, self.facts, self.layout = self.document["points"], leaves(cited(kind), kind), plan.of(FACTS, kind)

	def parts(self, **drives):
		return self.model.parts(verify.pose(self.document["joints"], drives))

	def result(self, fact, what, expected, measured, tolerance, unit="in"):
		self.rows.append({"fact": f"{self.kind}.{fact}", "what": what, "expected": round(float(expected), 3), "measured": round(float(measured), 3), "tolerance": tolerance, "unit": unit})

	def cited(self, fact, what, measured, tolerance, unit="in"):
		self.result(fact, what, self.facts[f"{self.kind}.{fact}"], measured, tolerance, unit)

	def placed(self, name, what, place):
		# a point of the points file where the model has it
		self.result("points", f"the points file's {name} {what}", 0.0, float(np.linalg.norm(np.subtract(self.points[name], place))) / INCH, 0.03)


radial = lambda p: np.hypot(p[..., 1], p[..., 2])
# the dip in a rocket's outline where its warhead ends: past which station, and
# between which radii
DIPS = {"hydra70": (8, 1.32, 1.35), "apkws": (8, 1.32, 1.35), "zuni": (12, 2.45, 2.475)}
# how far a rocket's cited length may stand from its cited parts' together
SLACK = {"hydra70": 0.15, "apkws": 0.32, "zuni": 0.15}


def reach(fins, turned):
	# How far off the axis a fin's tip stands, turned out about its hinge from
	# where it lies round the body, its curve's middle line
	middle, span, back = (fins["inner"] + fins["outer"]) / 2, math.radians(fins["span"]), math.radians(turned)
	hinge = fins.get("hinge", middle)
	across, up = middle * math.sin(span), middle * math.cos(span) - hinge
	return math.hypot(across * math.cos(back) - up * math.sin(back), across * math.sin(back) + up * math.cos(back) + hinge)


def total(name):
	# A rocket's length by its cited parts, tip to tail
	facts = leaves(FACTS[name], name)
	return sum(facts.get(f"{name}.{part}", 0.0) for part in ("fuze.length", "warhead", "section", "motor"))


def behind(name):
	# How far behind its tip a rocket's centre of gravity lies: cited, or
	# guessed where no source gives it
	facts = leaves(FACTS[name], name)
	return total(name) - facts.get(f"{name}.gravity", value(FACTS["layout"][name].get("gravity")))


def rocket(sheet):
	folded, opened = sheet.parts(open=0.0, hung=1.0), sheet.parts(open=1.0, hung=0.0)
	body = folded["body"].reshape(-1, 3)
	front, back = body[:, 0].max(), body[:, 0].min()
	station = lambda p: (front - p[:, 0]) / INCH
	s, r = station(body), radial(body) / INCH
	first = lambda chosen: float(s[chosen].min()) if chosen.any() else math.nan
	sheet.cited("length", "the fuze's tip to the nozzle's end", (front - back) / INCH, SLACK[sheet.kind])   # the Hydra 70's cited parts add up to 0.12 in less, the APKWS's to 0.30
	everything = np.concatenate([t.reshape(-1, 3) for t in folded.values()])
	sheet.cited("diameter", "the widest, fins folded and taped", 2 * radial(everything).max() / INCH, 0.03)
	across = f"{sheet.kind}.fuze.diameter"   # the Zuni's is measured, not cited
	ogive = first(r > (sheet.facts[across] / 2 if across in sheet.facts else max(size for _, size in value(sheet.layout["fuze"]))) + 0.04)
	sheet.cited("fuze.length", "the fuze's tip to the warhead's front", ogive, 0.02)
	if across in sheet.facts:
		sheet.cited("fuze.diameter", "the fuze across", 2 * r[s < ogive - 0.01].max() if (s < ogive - 0.01).any() else math.nan, 0.03)
	past, low, high = DIPS[sheet.kind]
	shoulder = first((s > past) & (r > low) & (r < high))
	sheet.cited("warhead", "the warhead's front to its shoulder", shoulder - ogive, 0.03)
	head = shoulder
	if f"{sheet.kind}.section" in sheet.facts:
		head = first((s > shoulder + 5) & (r > low) & (r < high))
		sheet.cited("section", "the warhead's shoulder to the motor's head", head - shoulder, 0.03)
	sheet.cited("motor", f"the {'warhead' if head == shoulder else 'section'}'s {'shoulder' if head == shoulder else 'end'} to the nozzle's end", (front - back) / INCH - head, 0.05)
	# the fins open: how many stand out past the body, and how far their tips
	# reach, where their hinges and curve put them with the chord straight out
	fins = value(sheet.layout["fins"])
	middle = front - sum(fins["station"]) / 2 * INCH
	wide = verify.cut(np.concatenate(list(opened.values())), (middle, 0, 0), (1, 0, 0)).reshape(-1, 3)
	out = wide[radial(wide) > (sheet.facts[f"{sheet.kind}.diameter"] / 2 + 0.42) * INCH] if len(wide) else wide
	bearings = np.sort(np.degrees(np.arctan2(out[:, 2], out[:, 1])) % 360) if len(out) else np.zeros(0)
	gaps = np.diff(np.append(bearings, bearings[:1] + 360))
	sheet.cited("fins", "the fins standing out, open", int((gaps > 45).sum()), 0, "fins")
	sheet.result("points", "the open fins' tips off the axis", reach(fins, value(sheet.layout["open"])), radial(out).max() / INCH if len(out) else math.nan, 0.08)
	if "wings" in sheet.layout:
		tips = {name: float(radial(t.reshape(-1, 3)).max()) / INCH for name, t in opened.items() if name.startswith("wing_")}
		sheet.cited("wings.count", "the wings standing out, open", sum(tip > sheet.facts[f"{sheet.kind}.diameter"] / 2 + 1 for tip in tips.values()), 0, "wings")
		sheet.cited("wings.span", "the open wings, tip to tip", 2 * min(tips.values(), default=math.nan), 0.05)
		sheet.result("wings.span", "the folded wings' reach inside the skin", 0, sum(float(radial(t.reshape(-1, 3)).max()) / INCH > sheet.facts[f"{sheet.kind}.diameter"] / 2 - 0.05 for name, t in folded.items() if name.startswith("wing_")), 0, "wings")
	if "gravity" in sheet.layout:   # guessed, no source giving it
		sheet.result("points", "the origin ahead of the nozzle's end", value(sheet.layout["gravity"]), -back / INCH, 0.03)
	else:
		sheet.cited("gravity", "the origin ahead of the nozzle's end", -back / INCH, 0.03)
	sheet.placed("nose", "on the fuze's tip", (front, 0, 0))
	sheet.placed("tail", "on the nozzle's end", (back, 0, 0))
	sheet.placed("gravity", "on the origin", (0, 0, 0))
	sheet.placed("mount", "on the origin", (0, 0, 0))


def pod(sheet):
	tris = np.concatenate(list(sheet.parts().values()))
	whole = tris.reshape(-1, 3)
	front, back = whole[:, 0].max(), whole[:, 0].min()
	faces = value(sheet.layout["faces"])
	at = lambda station: front - station * INCH
	sheet.cited("length", "the front ring's face to the aft ring's", (front - back) / INCH, 0.05)
	# across, where nothing stands on the skin: ahead of the forward lug, or of the label there
	labelled = [plate["station"] for plate in sheet.layout.get("plates", [])]
	station = next(s for s in (22.0, 16.0) if not any(low - 0.5 < s < high + 0.5 for low, high in labelled))
	bare = verify.cut(tris, (at(station), 0, 0), (1, 0, 0)).reshape(-1, 3)
	skin = radial(bare).max() / INCH if len(bare) else math.nan
	sheet.cited("diameter", "the pod across its bare skin", 2 * skin, 0.05)
	# the lugs, all that stands an inch clear of the skin
	standing = whole[whole[:, 1] > (skin + 1.0) * INCH] if math.isfinite(skin) else whole[:0]
	order = np.sort(standing[:, 0])
	split = order[np.argmax(np.diff(order))] if len(order) > 1 else math.nan
	pair = [standing[standing[:, 0] > split], standing[standing[:, 0] <= split]]   # forward first
	centres = [(p[:, 0].min() + p[:, 0].max()) / 2 if len(p) else math.nan for p in pair]
	sheet.cited("lugs.spacing", "the lugs' centres apart", (centres[0] - centres[1]) / INCH, 0.05)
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
	# the tubes: as many just inside each bulkhead as half way along, none
	# closed (but by the LAU-61's contact arms, at its aft face), each with a
	# place in the points file on its centre
	spec = value(sheet.layout["tubes"])
	end = faces["aft"] - 1.2 if "arms" in sheet.layout else sheet.facts[f"{sheet.kind}.length"] + 1
	found = [bores(tris, at(s), spec["bore"]) for s in (faces["front"] + 0.2, sheet.facts[f"{sheet.kind}.length"] / 2, min(end - 1, faces["aft"] - 0.2))]
	sheet.cited("capacity", "the tubes at the front, middle and aft, the least", min(len(f) for f in found), 0, "tubes")
	middle = found[1]
	narrowest = min((least for f in found for _, least, _ in f), default=math.nan)
	sheet.result("calibre", "the narrowest bore across", 2 * spec["bore"], 2 * narrowest / INCH, 0.03)
	sheet.result("capacity", f"the tubes closed anywhere{' ahead of their contacts' if 'arms' in sheet.layout else ''}", 0, sum(crossings(tris, centre, at(end), front + INCH) > 0 for centre, _, _ in middle) if middle else math.nan, 0, "tubes")
	places = [t["place"] for t in sheet.points["tubes"]]
	miss = [min((float(np.linalg.norm(np.subtract(p[1:], centre))) for centre, _, _ in middle), default=math.nan) for p in places]
	sheet.result("points", "the points file's tubes off their bores' centres, the most", 0.0, max(miss) / INCH if miss else math.nan, 0.03)
	apart = min((math.dist(p, q) for i, p in enumerate(places) for q in places[:i]), default=math.nan)
	sheet.result("points", "the nearest two places apart, a tube's pitch", spec["pitch"], apart / INCH, 0.03)
	numbers = sorted(t["number"] for t in sheet.points["tubes"])
	sheet.cited("capacity", "the places numbered from 1 with none missing", len(numbers) if numbers == list(range(1, len(numbers) + 1)) else math.nan, 0, "tubes")
	# a loaded rocket's tip, its own origin on the place
	name, seated = sheet.layout["rocket"], sheet.layout["seated"]
	round_, tip = leaves(FACTS[name], name), behind(name)
	tips = [(front - p[0]) / INCH - tip for p in places] or [math.nan]
	for what, pick in (("least", min), ("most", max)):
		sheet.result("points", f"the loaded rockets' tips aft of the front face, the {what}", seated, pick(tips), 0.03)
	# each other rocket it takes, in the same tubes
	for other, stands in sheet.layout.get("loads", {}).items():
		listed = sheet.points.get("loads", {}).get(other, {}).get("tubes", [])
		miss = [math.dist(own["place"], (front - (stands + behind(other)) * INCH, *t["place"][1:])) for t, own in zip(sheet.points["tubes"], listed) if t["number"] == own["number"]]
		sheet.result("points", f"each {other}'s place off its tube's and its tip's, the most", 0.0, max(miss) / INCH if len(miss) == len(numbers) else math.nan, 0.03)
	# the origin: the centre of gravity with a rocket in every tube
	empty, count, load, weight = value(sheet.layout["gravity"])["empty"], sheet.facts[f"{sheet.kind}.capacity"], round_[f"{name}.weight"], sheet.facts[f"{sheet.kind}.weight"]
	balance = (weight * empty + count * load * (seated + tip)) / (weight + count * load)
	sheet.result("points", "the origin aft of the front face, the loaded pod's balance", balance, front / INCH, 0.03)
	sheet.placed("nose", "on the front ring's face", (front, 0, 0))
	sheet.placed("tail", "on the aft ring's face", (back, 0, 0))
	sheet.placed("gravity", "on the origin", (0, 0, 0))
	sheet.placed("empty", "on the empty pod's balance", (at(empty), 0, 0))
	sheet.placed("mount", "on the skin between the lugs", (sum(centres) / 2, skin * INCH, 0))
	for i, name in enumerate(("forward", "aft")):
		sheet.result("points", f"the points file's {name} lug off its lug", 0.0, float(np.linalg.norm(np.subtract(sheet.points["lugs"][i], (centres[i], skin * INCH, 0)))) / INCH, 0.03)


def measure(kind, glb, points):
	sheet = Sheet(kind, glb, points)
	(pod if "tubes" in sheet.layout else rocket)(sheet)
	size = picture(glb)
	if size:
		atlas(sheet, size)
	return sheet.rows


def failed(r):
	# past its tolerance, or nothing measured (NaN compares false against any tolerance, and would pass)
	return not math.isfinite(r["measured"]) or abs(r["measured"] - r["expected"]) > r["tolerance"]


def unaccounted(kind, results):
	measured = {r["fact"] for r in results}
	return [k for k in leaves(FACTS[kind], kind) if k not in measured and k not in EXEMPT]


def main():
	kind, glb, points = sys.argv[1:4]
	results = measure(kind, glb, points)
	failures = [r for r in results if failed(r)]
	for r in results:
		miss = r["measured"] - r["expected"]
		off = f"{miss:+.3f} in ({miss * 25.4:+.1f} mm; +-{r['tolerance']})" if r["unit"] == "in" else f"{miss:+.0f}"
		print(f"{'FAIL' if r in failures else 'ok':5s} {r['fact']:20s} {r['what']:62s} {r['expected']:9.3f} {r['measured']:9.3f} {r['unit']}, off {off}")
	missing = unaccounted(kind, results)
	for name in missing:
		print(f"FAIL  {name}: neither measured nor exempt")
	print(f"{len(results)} measurements, {len(failures)} outside tolerance, {len(missing)} unaccounted")
	sys.exit(1 if failures or missing else 0)


if __name__ == "__main__":
	main()
