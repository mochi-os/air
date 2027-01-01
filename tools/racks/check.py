# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a built rack back against its facts (facts.json), by its shape
# alone, since a painted build keeps only one material: its length, width and
# height, its own lugs' spacing and form, its units' cant, their hooks'
# spacing, the stores its sway braces close on, its centre of gravity, where
# a smart rack's cable reaches a hung store, where
# the points file puts everything it names, that no faces lie on others, and on
# a painted build that every face finds its own paint in the atlas. Every cited size is measured or
# listed in EXEMPT with the reason, so a new fact cannot go unchecked. Exits
# non-zero on a miss past its tolerance.
#
# usage: python3 -I check.py KIND MODEL.glb POINTS.json   (KIND: bru33, bru55)
import io, json, math, struct, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "verify"), str(HERE), str(HERE.parent)]
import model as verify  # noqa: E402
from islands import doubled  # noqa: E402
from layers import layers  # noqa: E402
from paint import kind as merged  # noqa: E402

FACTS = json.loads((HERE / "facts.json").read_text())
INCH = 0.0254
# Where every source and photo has been tried and none shows a value, it is
# guessed (user, 2026-12-07): every facts.json text saying so (verify's GUESS
# words) is listed here with how many guesses it holds, what was guessed and
# why no source served, or test_check fails; a text that gains a guess fails
# again until its entry says what the new one is
GUESSES = {
	"layout.bru33.unit.finger.where": (1, "0.62 in (15.7 mm) past the lug's middle, enough to carry it: every photo that looks up into a unit has a store hung on it"),
	"layout.bru33.unit.pads.where": (1, "tilted 25 degrees, between what a 10 in and a 16 in store need: the real cups swivel to suit"),
	"layout.bru33.unit.inner.where": (1, "the inner plate's edge ahead of its middle, taken from the outer plate's: the photo from below sees the other half"),
	"layout.bru33.unit.arming.where": (1, "the arming units' boxes, read off two photos from below that show them in shadow"),
	"layout.bru33.unit.data.where": (1, "the data plates' places and sizes on a unit's top, read off the one photo that shows them, too small to letter"),
	"layout.bru33.tail.arm.where": (1, "how thick the tail's arms are fore and aft: the one sharp photo sees them from ahead"),
	"layout.bru33.tail.harness.where": (1, "the rocket harness's run and plug: the photos show it differently stowed, and no rack seen names itself a BRU-33 with it"),
	"layout.bru33.handling.where": (1, "0.55 in (14 mm) thick: the one sharp photo sees the ears face on"),
	"layout.bru33.beam.where": (1, "how far aft the belly's beam runs: to the tail fairing, since the one photo from below hides its end behind the nearer unit"),
	"layout.bru33.finishes.where": (1, "the bare metals', lugs' and blacks' shades, sampled in three photos in sun and shade: no source gives them"),
	"layout.bru33.tail.screws.where": (1, "where the tail's three screws stand: the one photo of its underside has no camera solved"),
	"layout.bru33.lettering.where": (1, "that this rack is lettered as the BRU-55 is: no photo of a rack taken as a BRU-33 shows its nose's top"),
	"layout.bru33.surfaces.where": (1, "how each finish shines, as numbers: the photos show which is the sharper light, and nothing gives its level"),
	"layout.bru33.wear.where": (2, "how much dirt and chipping: the photos' racks run from clean to worn, and none names its age"),
	"layout.bru55.unit.rise.where": (1, "how thick the end caps' riveted plates are, 0.05 in (1.3 mm): the photos show only the line of shadow at their edges"),
	"layout.bru55.unit.doubler.rivets.where": (1, "where the four rivets on the tail cap's top stand: the one photo that shows them sees that face at a graze"),
	"layout.bru55.unit.outlet.where": (1, "how far out along the cap's end the cable's connector stands, and which way the cable leaves it: the photos that show it all see it from the side"),
	"layout.bru55.tail.holder.where": (1, "0.4 in (10 mm) for how thick the fork that holds the cable's plug is: the sharp photo sees it face on"),
	"layout.bru55.tail.cable.where": (1, "the bend the cable makes between its connector and its plug: no photo shows it put away in its holder"),
	"layout.bru55.surfaces.where": (1, "how the connectors, tapes and ring shine, as numbers: nothing gives their level"),
}

# by the fact's own name, whichever rack's it is
EXEMPT = {
	"weight": "a weight, not a shape: the jet's store catalogue takes it",
	"lug.corner": "the lug's corner radius: part of the outline ../bombs/test_build.py holds to the same drawing",
	"lug.draft": "the lug's draft angle: part of the outline ../bombs/test_build.py holds to the same drawing",
}


def value(entry):
	return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


def shoulder(widths):
	# how high a lug's drafted bail turns out to its flare, and the flare's
	# lean, degrees from level, from its width fore and aft at four heights, two
	# on the flare and two on the bail over it: where the lines through each
	# pair meet
	(a, wide), (b, less), (c, thick), (d, thin) = widths
	flare, draft = (less - wide) / (b - a), (thin - thick) / (d - c)
	return (wide - flare * a - thick + draft * c) / (draft - flare) if abs(draft - flare) > 0.1 else math.nan, math.degrees(math.atan2(2, -flare))   # one straight side turns nowhere


def leaves(table, path):
	# the cited sizes under a table, by their paths
	out = {}
	for key, entry in table.items():
		if isinstance(entry, dict):
			out.update({f"{path}.{key}": entry["value"]} if "value" in entry else leaves(entry, f"{path}.{key}"))
	return out


def sizes(kind):
	# a rack's cited sizes, its base's among them
	return leaves(merged(FACTS, kind), kind)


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


class Sheet:
	# The measurements of one model, as they are taken
	def __init__(self, kind, glb, points):
		self.kind, self.rows = kind, []
		self.model, self.document = verify.Model(glb), json.loads(Path(points).read_text())
		self.points, self.facts, self.layout = self.document["points"], sizes(kind), merged(FACTS["layout"], kind)

	def parts(self, **drives):
		return self.model.parts(verify.pose(self.document["joints"], drives))

	def result(self, fact, what, expected, measured, tolerance, unit="in"):
		self.rows.append({"fact": f"{self.kind}.{fact}", "what": what, "expected": round(float(expected), 3), "measured": round(float(measured), 3), "tolerance": tolerance, "unit": unit})

	def cited(self, fact, what, measured, tolerance, unit="in"):
		self.result(fact, what, self.facts[f"{self.kind}.{fact}"], measured, tolerance, unit)

	def placed(self, name, what, place):
		# a point of the points file where the model has it
		self.result("points", f"the points file's {name} {what}", 0.0, float(np.linalg.norm(np.subtract(self.points[name], place))) / INCH, 0.03)


def normals(tris):
	# each triangle's unit normal and area
	n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
	size = np.linalg.norm(n, axis=1)
	return n / np.maximum(size, 1e-15)[:, None], size / 2


def weighted(values, weights):
	# the middle of some values by their weights; NaN of none
	if not len(values):
		return math.nan
	order = np.argsort(values)
	total = np.cumsum(weights[order])
	return float(values[order][np.searchsorted(total, total[-1] / 2)])


def rack(sheet):
	# The model's axes: x forward, y up toward the rack's lugs, z to the right
	parts = sheet.parts()
	body = parts["body"]
	whole = body.reshape(-1, 3)
	front, back = whole[:, 0].max(), whole[:, 0].min()
	sheet.cited("length", "the nose's end to the tail's", (front - back) / INCH, 0.05)
	unit = value(sheet.layout["unit"])
	plain = lambda k: value(unit[k])
	# the crown the lugs stand on: the strongback's level top on the middle
	# plane, over the rack's middle
	level = verify.cut(body, (0, 0, 0.5 * INCH), (0, 0, 1)).reshape(-1, 3)
	level = level[np.abs(level[:, 0]) < 6 * INCH]
	crown = level[:, 1].max() if len(level) else math.nan
	# the lugs, all that stands an inch clear of the crown near the middle plane
	standing = whole[(whole[:, 1] > crown + 1.2 * INCH) & (np.abs(whole[:, 2]) < 2 * INCH)]
	order = np.sort(standing[:, 0])
	split = order[np.argmax(np.diff(order))] if len(order) > 1 else math.nan
	pair = [standing[standing[:, 0] > split], standing[standing[:, 0] <= split]]   # forward first
	centres = [(p[:, 0].min() + p[:, 0].max()) / 2 if len(p) else math.nan for p in pair]
	sheet.cited("lugs.spacing", "the lugs' centres apart", (centres[0] - centres[1]) / INCH, 0.05)
	for i, name in enumerate(("forward", "aft")):
		sheet.cited("lug.height", f"the {name} lug's top over the crown", (pair[i][:, 1].max() - crown) / INCH if len(pair[i]) else math.nan, 0.03)
		near = body[(np.abs(body[:, :, 0] - centres[i]) < 1.8 * INCH).all(1) & (np.abs(body[:, :, 2]) < 1.8 * INCH).all(1) & (body[:, :, 1] > crown + 0.65 * INCH).any(1)]
		head = verify.cut(near, (0, crown + 1.1 * INCH, 0), (0, 1, 0)).reshape(-1, 3)
		sheet.cited("lug.width", f"the {name} lug across", np.ptp(head[:, 2]) / INCH if len(head) else math.nan, 0.05)
		sheet.cited("lug.eye", f"the {name} lug's eye across", 2 * np.abs(head[:, 2]).min() / INCH if len(head) else math.nan, 0.03)
		bar = verify.cut(near, (0, 0, 0.0001), (0, 0, 1)).reshape(-1, 3)
		sheet.cited("lug.crossbar", f"the {name} lug's crossbar over the crown", (bar[:, 1].min() - crown) / INCH if len(bar) else math.nan, 0.03)
		top = bar[bar[:, 1] > bar[:, 1].max() - 0.34 * INCH] if len(bar) else bar
		sheet.cited("lug.blade", f"the {name} lug's bail across its crown", np.ptp(top[:, 0]) / INCH if len(top) else math.nan, 0.05)
		cuts = [(up, verify.cut(near, (0, crown + up * INCH, 0), (0, 1, 0)).reshape(-1, 3)) for up in (0.75, 0.95, 1.2, 1.35)]
		turn, lean = shoulder([(up, np.ptp(c[:, 0]) / INCH) for up, c in cuts]) if all(len(c) for _, c in cuts) else (math.nan, math.nan)
		sheet.cited("lug.shoulder", f"the {name} lug's shoulder under its top", (pair[i][:, 1].max() - crown) / INCH - turn if len(pair[i]) else math.nan, 0.05)
		sheet.cited("lug.flare", f"the {name} lug's flare from level", lean, 2)
	sheet.cited("gravity", "the origin aft of the forward lug", centres[0] / INCH, 0.03)
	# the units' outer plates: their lean, by the faces that make them
	facing, area = normals(body)
	middles = body.mean(1)
	hooks, feet = [], []
	for side, name in ((-1, "left"), (1, "right")):
		seat = sheet.points["seats"][name]
		up = np.asarray(seat["up"], float)
		out = np.array([0, up[2], -up[1]]) * -side   # out from the plate, square to a hung store's own up
		# the plate itself, not what stands on it: most of what faces out
		plate = (middles[:, 2] * side > seat["top"][2] * side + 0.9 * INCH) & (facing[:, 2] * side > 0.97) & (np.abs(middles[:, 0]) < 12.4 * INCH)
		plate[plate] &= np.abs(middles[plate] @ out - weighted(middles[plate] @ out, area[plate])) < 0.04 * INCH
		lean = np.degrees(np.arctan2(facing[plate, 1], np.abs(facing[plate, 2])))
		sheet.cited("cant", f"the {name} unit's plate from upright, its foot outboard", weighted(lean, area[plate]), 0.2, "deg")
		sheet.cited("cant", f"the {name} seat's lean, a store's lugs inboard", math.degrees(math.atan2(-up[2] * side, up[1])), 0.05, "deg")
		# the lowest the plate reaches
		skin = body[plate].reshape(-1, 3)
		feet.append(skin[:, 1].min() if len(skin) else math.nan)
		# the hooks' fingers, in the plane they stand in below the housing
		top = np.asarray(seat["top"], float)
		flat = verify.cut(body, top + out * 0.1 * INCH, out).reshape(-1, 3)
		under = (flat - top) @ up / INCH
		along = (flat[:, 0] - top[0]) / INCH
		fingers = along[(under > 0.55) & (under < 0.9) & (np.abs(along) < 8.5)]
		ahead, behind = fingers[fingers > 0], fingers[fingers < 0]
		sheet.cited("hooks.spacing", f"the {name} unit's hooks apart, each one's nose taken off", ahead.max() - behind.min() - 2 * plain("finger") if len(ahead) and len(behind) else math.nan, 0.05)
		# a store's own lugs, 7 in either side of the seat, with a hook in each
		for way in (1, -1):
			held = fingers[np.abs(fingers - 7 * way) < 0.8]
			hooks.append(len(held) > 0)
		if f"{sheet.kind}.connector" in sheet.facts:
			# the smart rack's plug, just over its mouth: aft of the aft hook,
			# and on the line of the hooks as a store's own connector is
			mouth = top + up * (plain("top") - value(value(sheet.layout["tail"])["cable"])["plug"]["mouth"] + 0.1) * INCH
			plug = verify.cut(body, mouth, up).reshape(-1, 3) - top
			plug = np.stack([plug[:, 0], plug @ out], -1)[(plug[:, 0] < -19 * INCH) & (np.abs(plug @ out) < 2 * INCH)] / INCH
			middle = (plug.min(0) + plug.max(0)) / 2 if len(plug) else (math.nan, math.nan)
			sheet.cited("connector", f"the {name} plug aft of the aft hook", -7 - middle[0], 0.1)
			sheet.result("points", f"the {name} plug off the line of the hooks", 0.0, middle[1], 0.1)
	beside = body[(np.abs(body[:, :, 0]) < 12 * INCH).all(1)]   # between the fairings
	sheet.cited("width", "across the units' brace arms", np.ptp(beside[:, :, 2]) / INCH, 0.5)
	# the maker gives whole inches and does not say what they take in; the
	# photos put the plates' lowest ears 6.33 down, 8.6 under the lugs' tops
	sheet.cited("height", "the lugs' tops to the plates' lowest point", (whole[(np.abs(whole[:, 2]) < 2 * INCH), 1].max() - min(feet)) / INCH, 0.7)
	sheet.result("points", "the seats' hooks standing where a store's lugs come", 4, sum(hooks), 0, "hooks")
	# the sway braces closed on the narrowest and widest store: how wide a one
	# their pads stand round, its top at the seat, the ejector pistons on it
	for fact in ("smallest", "largest"):
		wide = sheet.facts[f"{sheet.kind}.stores.{fact}"]
		closed = sheet.parts(**{"braces.left": wide * INCH, "braces.right": wide * INCH})
		for name in ("left", "right"):
			seat = sheet.points["seats"][name]
			up, top = np.asarray(seat["up"], float), np.asarray(seat["top"], float)
			axis = top - up * wide / 2 * INCH
			pads = closed[f"brace_{name}"].reshape(-1, 3) - axis
			off = np.hypot(pads[:, 2] * up[1] - pads[:, 1] * up[2], pads @ up)
			sheet.cited(f"stores.{fact}", f"the {name} pads closed on the {fact} store stand round", 2 * off.min() / INCH, 0.3)
			sheet.result("points", f"the {name} pistons off the top of the {fact} store", 0.0, float(((closed[f"piston_{name}"].reshape(-1, 3) - top) @ up).min()) / INCH, 0.05)
	middle = (centres[0] + centres[1]) / 2
	sheet.placed("gravity", "on the origin", (0, 0, 0))
	sheet.placed("mount", "on the crown between the lugs", (middle, crown, 0))
	for i, name in enumerate(("forward", "aft")):
		sheet.result("points", f"the points file's {name} lug off its lug", 0.0, float(np.linalg.norm(np.subtract(sheet.points["lugs"][i], (centres[i], crown, 0)))) / INCH, 0.03)
	for name, end in (("nose", front), ("tail", back)):
		sheet.result("points", f"the points file's {name} off its end", 0.0, abs(sheet.points[name][0] - end) / INCH, 0.03)
	left, right = (np.asarray(sheet.points["seats"][k]["top"], float) for k in ("left", "right"))
	sheet.result("points", "the seats' places, a mirror of each other across", 0.0, float(np.linalg.norm(left[1:] * (1, -1) - right[1:])) / INCH, 0.03)
	sheet.result("points", "the seats' stations about the unit's middle, either side", 2 * middle / INCH, (left[0] + right[0]) / INCH, 0.03)


def measure(kind, glb, points):
	sheet = Sheet(kind, glb, points)
	rack(sheet)
	sheet.rows += layers(glb)
	size = picture(glb)
	if size:
		atlas(sheet, size)
	return sheet.rows


def failed(r):
	# past its tolerance, or nothing measured (NaN compares false against any tolerance, and would pass)
	return not math.isfinite(r["measured"]) or abs(r["measured"] - r["expected"]) > r["tolerance"]


def unaccounted(kind, results):
	measured = {r["fact"] for r in results}
	return [k for k in sizes(kind) if k not in measured and k.split(".", 1)[1] not in EXEMPT]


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
