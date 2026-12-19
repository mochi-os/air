# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Measures a bomb's shape off single photos (photos.json beside this file).
# Each entry is one round in one photo, of the bomb its "bomb" names (the
# BLU-111 if none), whose cited sizes scale it. --trace follows its outline column by
# column in the photo itself and keeps it in outlines.json, so the rest runs
# without the images. Then:
#
# - the axis is fitted through the outline's middles over the entry's "axis"
#   columns, where both edges show;
# - the scale across the axis comes from the cited diameter over the case's
#   "parallel" stretch, from the width where both edges show there and from
#   twice an edge's distance off the axis where one does. With "level" it is
#   held constant along the body (a long lens: the widths do not change with
#   depth), else it runs along the axis as the stretch's width does;
# - the stations come from the missiles' projective map (../missiles/
#   measure.py stations()), pinned by two marks a cited distance apart (the
#   lugs), and counted from the "nose" mark: the case's nose face. An entry
#   with no "known" marks is a body square to the line of sight, "level": its
#   stations take the scale across from the cited diameter. A "ring"
#   of cited station (the fin's joint) pins the map's perspective in place of
#   the stretch's widths. A mark given as several points is read at their
#   mean: a ring's crossings of the top and bottom of the outline, whose mean
#   lies over the ring's centre however the round is turned, or the like
#   corners of two opposite fins;
# - every column's edge is read as a distance off the axis: the outline of a
#   body of revolution lies one radius either side of its axis's image in any
#   view, so each edge reads the profile alone, and a column where one is lost
#   still reads it from the other.
#
# - "fins" reads the fin's planform: each fin edge followed along its guide,
#   fitted as a line, and the corners found where the lines meet. Two
#   opposite fins (an X-configured fin seen from the side: one beyond the
#   body, the other this side of it) lie either side of the axis by the same
#   offset, so their like corners' mean is the axis at those corners' station
#   and their difference is the span's image. Any point on a fin is then a
#   station and a distance off the axis, and the third fin's offset comes
#   from its own tip corners.
# - "traces" follows any other outline along its guide (a plug's head, the
#   fin's aft end), each point read as a station and a distance off the axis;
#   one marked "dome" (a round head) is also fitted by a sphere on the axis
#   (dome()), and runs over its tip.
#
# --stipple reads the coating's stipple off a patch of plain paint (stipple()),
# and off the shading paint.py's bumps give under a light 45 deg off the
# surface's normal, at each size and depth asked.
#
# usage: python3 -I measure.py [--trace]   (prints each entry's marks, then the
# profile's medians over every entry and edge, then each fin's planform)
#        python3 -I measure.py --stipple PHOTO X0 Y0 X1 Y1 PITCH [SIZE:DEPTH ...]
#        (PITCH: the patch's inches a pixel)
import json, math, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from missiles.measure import stations  # noqa: E402

# A band of the profile read as one: the medians are taken over each inch
BIN = 1.0


def facts():
	return json.loads((HERE / "facts.json").read_text())


def smooth(image, sigma):
	# A Gaussian blur along both axes, edges held
	reach = int(3 * sigma)
	kernel = np.exp(-0.5 * (np.arange(-reach, reach + 1) / sigma) ** 2)
	kernel /= kernel.sum()
	for axis in (0, 1):
		image = np.apply_along_axis(lambda v: np.convolve(np.pad(v, reach, mode="edge"), kernel, mode="valid"), axis, image)
	return image


def trace(pixels, box, edges):
	# Each edge's row in every column it spans: the strongest colour step within
	# its reach of its guide line (smoothed, all three channels), placed to a
	# tenth of a pixel by a parabola through the peak. pixels: the box's RGB as
	# floats in 0..1, rows down; box: its [x0, y0, x1, y1] in the photo. An edge
	# with "rise" takes only steps whose brightness rises going down the column
	# (dark above, light below), with "fall" the opposite
	x0, y0 = box[0], box[1]
	blurred = np.stack([smooth(pixels[..., c], 1.5) for c in range(3)], -1)
	step = np.zeros_like(blurred)
	step[1:-1] = (blurred[2:] - blurred[:-2]) / 2
	strength = np.sqrt((step ** 2).sum(-1))
	rising = step.mean(-1)
	out = {}
	for name, edge in edges.items():
		guide = np.asarray(edge["guide"], float)
		reach = edge.get("reach", 20)
		rows = {}
		for x in range(int(guide[0, 0]), int(guide[-1, 0]) + 1):
			column = x - x0
			if not 0 <= column < pixels.shape[1]:
				continue
			centre = np.interp(x, guide[:, 0], guide[:, 1]) - y0
			low, high = max(int(centre - reach), 1), min(int(centre + reach), pixels.shape[0] - 2)
			if high <= low:
				continue
			value = strength[low:high + 1, column].copy()
			if edge.get("sense") == "rise":
				value[rising[low:high + 1, column] < 0] = 0
			elif edge.get("sense") == "fall":
				value[rising[low:high + 1, column] > 0] = 0
			i = int(np.argmax(value))
			if value[i] < edge.get("floor", 0.02):
				continue
			offset = 0.0
			if 0 < i < len(value) - 1:
				curve = value[i - 1] + value[i + 1] - 2 * value[i]
				if curve < 0:
					offset = 0.5 * (value[i - 1] - value[i + 1]) / curve
			rows[x] = round(low + i + offset + y0, 2)
		out[name] = rows
	return out


def sample(image, points):
	# The image bilinearly read at (N, 2) points (x, y), each channel
	h, w = image.shape[:2]
	x = np.clip(points[:, 0], 0, w - 1.001)
	y = np.clip(points[:, 1], 0, h - 1.001)
	x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
	fx, fy = (x - x0)[:, None], (y - y0)[:, None]
	return (image[y0, x0] * (1 - fx) * (1 - fy) + image[y0, x0 + 1] * fx * (1 - fy) + image[y0 + 1, x0] * (1 - fx) * fy
		+ image[y0 + 1, x0 + 1] * fx * fy)


def follow(pixels, box, edge):
	# An edge in any direction: at every pixel along its guide polyline, the
	# strongest colour step across the guide within its reach, placed to a
	# tenth of a pixel by a parabola through the peak. The guide's normal
	# points to its right going along it (rows down: a guide drawn left to
	# right looks down); "rise" takes only steps brightening along the normal,
	# "fall" the opposite. Returns [x, y] points in the photo
	x0, y0 = box[0], box[1]
	blurred = np.stack([smooth(pixels[..., c], 1.0) for c in range(3)], -1)
	guide = np.asarray(edge["guide"], float) - [x0, y0]
	reach = edge.get("reach", 6)
	offsets = np.arange(-reach, reach + 0.25, 0.5)
	out = []
	for a, b in zip(guide[:-1], guide[1:]):
		length = float(np.linalg.norm(b - a))
		along = (b - a) / length
		normal = np.array([-along[1], along[0]])
		for t in np.arange(0.0, length, 1.0):
			centre = a + along * t
			line = sample(blurred, centre + offsets[:, None] * normal)
			step = np.zeros_like(line)
			step[1:-1] = (line[2:] - line[:-2]) / 2
			value = np.sqrt((step ** 2).sum(-1))
			if edge.get("sense") == "rise":
				value[step.mean(-1) < 0] = 0
			elif edge.get("sense") == "fall":
				value[step.mean(-1) > 0] = 0
			i = int(np.argmax(value))
			if value[i] < edge.get("floor", 0.01) or not 0 < i < len(value) - 1:
				continue
			curve = value[i - 1] + value[i + 1] - 2 * value[i]
			shift = 0.5 * (value[i - 1] - value[i + 1]) / curve if curve < 0 else 0.0
			point = centre + (offsets[i] + shift * 0.5) * normal + [x0, y0]
			out.append([round(float(point[0]), 2), round(float(point[1]), 2)])
	return out


def line(points):
	# A straight line through points by total least squares, those more than
	# three times the median miss off it dropped and the fit repeated: its
	# centre, unit direction and the rms miss of the points kept
	points = np.asarray(points, float)
	keep = np.ones(len(points), bool)
	for _ in range(3):
		centre = points[keep].mean(0)
		direction = np.linalg.svd(points[keep] - centre)[2][0]
		normal = np.array([-direction[1], direction[0]])
		miss = np.abs((points - centre) @ normal)
		keep = miss <= max(3 * float(np.median(miss)), 0.5)
	return centre, direction, float(np.sqrt((miss[keep] ** 2).mean()))


def ring(points, top, bottom):
	return arc(points, top, bottom)[0]


def arc(points, top, bottom):
	# The centre of a ring seen as the arc of its near half: an ellipse whose
	# ends lie on the top and bottom of the outline (each read at the arc's
	# nearest traced column), x = centre + tilt (y - middle) - bulge sqrt(1 -
	# ((y - middle) / half)^2), linear in the centre, tilt and bulge. A free
	# ellipse fit wanders along the normal when the ring is nearly edge on and
	# its arc nearly straight; here the bulge then goes to zero and the centre
	# stays on the arc
	points = np.asarray(points, float)

	def outline(rows, x):
		columns = np.array(sorted(rows), float)
		return float(rows[int(columns[np.argmin(np.abs(columns - x))])])

	upper = outline(top, points[np.argmin(points[:, 1]), 0])
	lower = outline(bottom, points[np.argmax(points[:, 1]), 0])
	middle, half = (upper + lower) / 2, (lower - upper) / 2
	y = np.clip((points[:, 1] - middle) / half, -1, 1)
	design = np.stack([np.ones_like(y), points[:, 1] - middle, -np.sqrt(1 - y * y)], 1)
	centre, tilt, bulge = np.linalg.lstsq(design, points[:, 0], rcond=None)[0]
	return np.array([centre, middle]), float(bulge), float(half)


def dome(rows):
	# A round head's silhouette, (station, distance off the axis) rows, as a
	# sphere centred on the axis: (s - c)^2 + r^2 = R^2 is linear in c and
	# R^2 - c^2. Its centre's station, its radius and the rms of the rows'
	# distances off it
	rows = np.asarray(rows, float)
	design = np.stack([2 * rows[:, 0], np.ones(len(rows))], 1)
	(centre, rest), *_ = np.linalg.lstsq(design, rows[:, 0] ** 2 + rows[:, 1] ** 2, rcond=None)
	radius = math.sqrt(rest + centre * centre)
	miss = np.hypot(rows[:, 0] - centre, rows[:, 1]) - radius
	return float(centre), radius, float(np.sqrt(np.mean(miss ** 2)))


def meet(first, second):
	# Where two lines (centre, direction, ...) cross
	(c1, d1), (c2, d2) = first[:2], second[:2]
	t = np.linalg.solve(np.array([d1, -d2]).T, c2 - c1)
	return c1 + t[0] * d1


def bands(pixels, box, top, span, inset):
	# The yellow bands' edges along the body, read `inset` pixels inside its
	# top edge: each column's yellowness (red and green over blue, over a 3 by
	# 3 patch), and each crossing of the level half way between the paint's and
	# the bands' medians, to a tenth of a pixel. Returns the crossings' columns
	# in order. A band's edge meets the top of the outline over its centre
	# whichever way the round is turned, but a point below the top lies on the
	# ring's near side, and shows moved along the body (edged() reads it back)
	x0, y0 = box[0], box[1]
	yellow = (pixels[..., 0] + pixels[..., 1]) / 2 - pixels[..., 2]
	columns, values = [], []
	for x in range(span[0], span[1] + 1):
		if x not in top:
			continue
		row, column = int(round(top[x] + inset)) - y0, x - x0
		if not (1 <= row < pixels.shape[0] - 1 and 1 <= column < pixels.shape[1] - 1):
			continue
		columns.append(x)
		values.append(float(yellow[row - 1:row + 2, column - 1:column + 2].mean()))
	values = np.array(values)
	if len(values) < 10:
		return []
	low, high = np.percentile(values, 10), np.percentile(values, 90)
	level = (low + high) / 2
	above = values >= level
	out = []
	for i in range(1, len(values)):
		if above[i] != above[i - 1] and columns[i] - columns[i - 1] == 1:
			out.append(round(columns[i - 1] + (level - values[i - 1]) / (values[i] - values[i - 1]), 1))
	return out


def edged(crossings, radius):
	# The bands' edges where they meet the top of the outline, from their
	# crossings read at several insets. A ring of radius R pixels, its point i
	# pixels below its top, lies sqrt(2 i R - i^2) round toward the camera, and
	# shows moved along the body by that times the sine of the round's turn out
	# of the image plane, the same for every ring of one round: one least
	# squares fit of every edge's column at the top and that sine, over every
	# inset that reads the same number of edges. crossings: {inset: [columns]};
	# radius(x): the ring's radius in pixels at column x. Returns the columns
	# and the sine (positive: moved toward smaller columns)
	counts = {}
	for inset, xs in crossings.items():
		counts.setdefault(len(xs), []).append(inset)
	count = max(counts, key=lambda n: (len(counts[n]), n))
	used = sorted(counts[count], key=float)
	if count == 0 or len(used) < 2:
		raise ValueError(f"the bands read {count} edges at only {len(used)} insets")
	rows, values = [], []
	for inset in used:
		i = float(inset)
		for k, x in enumerate(crossings[inset]):
			row = np.zeros(count + 1)
			row[k] = 1.0
			row[count] = -np.sqrt(max(2 * i * radius(x) - i * i, 0.0))
			rows.append(row)
			values.append(x)
	solution = np.linalg.lstsq(np.array(rows), np.array(values), rcond=None)[0]
	return [float(x) for x in solution[:count]], float(solution[count])


def inside(x, spans):
	return any(a <= x <= b for a, b in spans)


def pinned(nose, forward, aft, spacing, ring, station):
	# The projective map's perspective (its gamma over alpha) that puts a ring
	# `station` inches aft of the nose, the lugs `spacing` apart: all positions
	# along the axis in pixels. A sign change found on a scan, then halved
	limit = 0.5 / max(abs(nose), abs(forward), abs(aft), abs(ring))

	def miss(r):
		alpha = (aft - forward) / ((1 - r * aft) * spacing)
		return ((ring - forward) / (1 - r * ring) - (nose - forward) / (1 - r * nose)) / alpha - station

	grid = np.linspace(-limit, limit, 2001)
	values = [miss(r) for r in grid]
	for i in range(len(grid) - 1):
		if values[i] * values[i + 1] <= 0:
			low, high = grid[i], grid[i + 1]
			for _ in range(60):
				middle = (low + high) / 2
				if miss(low) * miss(middle) <= 0:
					high = middle
				else:
					low = middle
			return (low + high) / 2
	raise ValueError(f"no perspective puts the ring at {station} in")


def measure(entry, outline, diameter, spacing, span=None):
	# One entry read: its marks' stations and distances off the axis, and each
	# edge's profile as (station, radius, column) rows. Its "known" marks lie
	# the lugs' cited spacing apart, or the entry's own "spacing" (a cited
	# length between other marks, where the lugs are hidden)
	spacing = entry.get("spacing", spacing)
	skip = entry.get("skip", [])
	top = {int(x): y for x, y in outline.get("top", {}).items() if not inside(int(x), skip + entry.get("skip_top", []))}
	bottom = {int(x): y for x, y in outline.get("bottom", {}).items() if not inside(int(x), skip + entry.get("skip_bottom", []))}
	rings = outline.get("rings", {})
	marks, shapes = {}, {}
	for k, v in entry["marks"].items():
		if isinstance(v, dict):
			if k not in rings:
				raise ValueError(f"{entry['file']}: ring {k} not traced (run --trace)")
			found = arc(rings[k], {int(x): y for x, y in outline["top"].items()}, {int(x): y for x, y in outline["bottom"].items()})
			marks[k] = found[0].reshape(1, 2)
			shapes[k] = found
		else:
			marks[k] = np.asarray(v, float).reshape(-1, 2)
	both = sorted(x for x in set(top) & set(bottom) if inside(x, entry["axis"]))
	if len(both) < 20:
		raise ValueError(f"{entry['file']}: {len(both)} columns show both edges where the axis is fitted")
	xs = np.array(both, float)
	middles = np.array([(top[x] + bottom[x]) / 2 for x in both])
	slope, intercept = np.polyfit(xs, middles, 1)
	direction = np.array([1.0, slope]) / np.hypot(1.0, slope)
	if np.dot(marks["nose"].mean(0) - np.array([xs.mean(), 0.0]), direction) < 0:
		direction = -direction
	normal = np.array([-direction[1], direction[0]])
	centre = np.array([xs.mean(), slope * xs.mean() + intercept])

	def frame(point):
		d = np.asarray(point, float) - centre
		return float(np.dot(d, direction)), float(np.dot(d, normal))

	def place(name):
		# a mark's position along the axis and its mean distance off it
		rows = [frame(p) for p in marks[name]]
		return float(np.mean([u for u, _ in rows])), float(np.mean([abs(v) for _, v in rows]))

	# the stretch's width in pixels along the axis: from both edges, else twice one's distance off it
	along, widths = [], []
	for x in range(int(entry["parallel"][0]), int(entry["parallel"][1]) + 1):
		seen = [frame((x, y))[1] for y in (top.get(x), bottom.get(x)) if y is not None]
		if len(seen) == 2:
			along.append(frame((x, (top[x] + bottom[x]) / 2))[0])
			widths.append(abs(seen[0] - seen[1]))
		elif len(seen) == 1:
			along.append(frame((x, top.get(x, bottom.get(x))))[0])
			widths.append(2 * abs(seen[0]))
	if len(widths) < 10:
		raise ValueError(f"{entry['file']}: {len(widths)} columns read the parallel stretch's width")
	along, widths = np.array(along), np.array(widths)
	known = entry.get("known")
	if known:
		forward, aft = (place(name)[0] for name in known)
	else:   # a body square to the line of sight: its stations from its width alone (stations())
		forward = aft = place("nose")[0]
	pin = entry.get("ring")
	turns = {}
	if entry.get("focal"):
		# the perspective from the lens: each ring's near half bulges by the
		# sine of the angle between the axis and its line of sight's square,
		# toward the tail when the nose is nearer; less the line of sight's own
		# angle off the principal ray (at the photo's centre), that is the
		# round's turn there, and the map's gamma over alpha is minus its
		# tangent over the focal length
		focal, principal = entry["focal"], entry["principal"]
		sense = 1.0 if direction[0] > 0 else -1.0
		for name, (at, bulge, half) in shapes.items():
			u = frame(at)[0]
			sight = math.atan((u - frame(principal)[0]) / focal)
			turns[name] = math.degrees(math.asin(np.clip(sense * bulge / half, -1, 1)) + sight)
		turn0 = math.radians(float(np.mean(list(turns.values()))))
		ratio = -math.tan(turn0) / focal
		ratio = ratio / (1 + ratio * frame(principal)[0])
		p = float(np.median(widths / (1 - ratio * along)))
		fit = np.array([-ratio * p, p])
	elif pin:
		ratio = pinned(place("nose")[0], forward, aft, spacing, place(pin["mark"])[0], pin["station"])
		p = float(np.median(widths / (1 - ratio * along)))
		fit = np.array([-ratio * p, p])
	elif entry.get("level"):
		fit = np.array([0.0, float(np.median(widths))])
	else:
		fit = np.polyfit(along, widths, 1)
	station, across = stations(forward, fit, diameter, (forward, aft, spacing) if known else None)
	read_diameter = None
	if entry.get("focal"):
		# through a lens of known focal length the scale across needs no cited
		# diameter: a length along the axis shows shortened by the cosine of
		# the turn where it lies, one across it not at all
		pixel = frame(principal)[0]

		def across(u):
			return math.cos(turn0 - math.atan((u - pixel) / focal)) * abs(station(u + 0.5) - station(u - 0.5))

		read_diameter = round(float(np.median(widths * np.array([across(u) for u in along]))), 3)
	zero = station(place("nose")[0])
	read = {}
	for name in marks:
		u, v = place(name)
		read[name] = {"station": round(station(u) - zero, 2), "off": round(v * across(u), 2)}
	profile = {}
	for edge, rows in (("top", top), ("bottom", bottom)):
		out = []
		for x, y in sorted(rows.items()):
			u, v = frame((x, y))
			out.append((station(u) - zero, abs(v) * across(u), x))
		profile[edge] = out
	edges, turn = [], None
	if outline.get("bands"):
		columns = sorted(top)

		def above(x):
			return float(np.interp(x, columns, [top[k] for k in columns]))

		found, sine = edged(outline["bands"], lambda x: abs(frame((x, above(x)))[1]))
		turn = round(float(np.degrees(np.arcsin(np.clip(sine, -1, 1)))), 1)
		edges = [round(station(frame((x, above(x)))[0]) - zero, 2) for x in found]
	result = {"marks": read, "profile": profile if entry.get("profile", True) else {}, "bands": sorted(edges), "turn": turn, "turns": {k: round(v, 1) for k, v in turns.items()}, "diameter": read_diameter,
		"scale": {"across": round(1 / across(0.0), 2), "along": round(1 / abs(station(1.0) - station(0.0)), 2)},
		"straight": round(float(np.std(widths - np.polyval(fit, along))), 2)}
	if entry.get("traces"):
		result["traces"] = {}
		for part in entry["traces"]:
			rows = [frame(p) for p in outline["traces"][part]]
			result["traces"][part] = [(station(u) - zero, abs(v) * across(u)) for u, v in rows]
	if outline.get("fins"):
		result["fins"] = planform(entry["fins"], outline["fins"], frame, lambda u: station(u) - zero, span / 2)
	return result


def planform(spec, traced, frame, station, half):
	# Each fin's corners and edges as stations and distances off the axis.
	# spec: {"opposite": [fin, fin], "fins": [...]}; traced: {"<fin>_<edge>":
	# [[x, y], ...]} for edges tip, leading, trailing and any root (where the
	# fin meets the body). frame(point) -> (u, v) along and across the axis in
	# pixels; station(u) -> inches; half: the cited span's half
	lines = {name: line(points) for name, points in traced.items() if len(points) >= 5}
	corners = {}
	for fin in spec["fins"]:
		corners[fin] = {"trailing": meet(lines[f"{fin}_tip"], lines[f"{fin}_trailing"]), "leading": meet(lines[f"{fin}_tip"], lines[f"{fin}_leading"])}
	first, second = spec["opposite"]
	axis = {k: (corners[first][k] + corners[second][k]) / 2 for k in ("trailing", "leading")}
	offsets = {first: sum(corners[first][k] - corners[second][k] for k in axis) / (4 * half)}
	offsets[second] = -offsets[first]
	for fin in spec["fins"]:
		if fin not in offsets:
			offsets[fin] = sum(corners[fin][k] - axis[k] for k in axis) / (2 * half)

	def flat(fin, point):
		# a point on a fin as (station, distance off the axis): the frame is
		# affine, so an offset's components are its end's frame less its start's
		u, v = frame(point)
		du, dv = np.subtract(frame(offsets[fin]), frame(np.zeros(2)))
		d = v / dv
		return station(u - d * du), d

	out = {"axis": {k: {"station": round(station(frame(p)[0]), 2), "off": round(frame(p)[1], 1)} for k, p in axis.items()}}
	for fin in spec["fins"]:
		row = {"tip": {k: round(flat(fin, p)[0], 2) for k, p in corners[fin].items()}}
		for edge in ("leading", "trailing", "root"):
			name = f"{fin}_{edge}"
			if name not in traced or name not in lines:
				continue
			flats = np.array([flat(fin, p) for p in traced[name]])
			slope, intercept = np.polyfit(flats[:, 1], flats[:, 0], 1)
			row[edge] = {"angle": round(math.degrees(math.atan(slope)), 2), "station": round(float(intercept), 2), "rms": round(lines[name][2], 2),
				"reach": [round(float(flats[:, 1].min()), 2), round(float(flats[:, 1].max()), 2)]}
			if edge == "root":
				row[edge]["points"] = [[round(float(s), 2), round(float(d), 2)] for s, d in flats[::10]]
		out[fin] = row
	return out


def stipple(lum, pitch):
	# A patch's stipple: its brightness relative to what it averages over half
	# an inch, as its spread and the distance (inches, down and across) where
	# its autocorrelation falls to 0.1. lum: linear luminance; pitch: inches a
	# pixel
	base = smooth(lum, 0.25 / pitch)
	relative = (lum / base - 1)[10:-10, 10:-10]
	spread = float(relative.std())
	relative = relative - relative.mean()
	lengths = []
	for axis in (0, 1):
		n = relative.shape[axis]
		f = np.fft.rfft(relative, n=2 * n, axis=axis)
		correlation = np.fft.irfft(f * np.conj(f), axis=axis).take(range(n), axis=axis).mean(axis=1 - axis)
		below = np.nonzero(correlation / correlation[0] < 0.1)[0]
		lengths.append(float(below[0] * pitch) if len(below) else math.nan)
	return spread, lengths


def bumped(size, depth, pitch, n=220):
	# the shading paint.py's bumps (a flat patch of them, n pixels a side at
	# `pitch` inches) give under a light 45 deg off the normal, softened by a
	# pixel as a lens would
	sys.path.insert(0, str(HERE))
	import paint
	r, c = np.mgrid[0:n, 0:n]
	where = np.stack([c * pitch * paint.INCH, np.full(c.shape, 0.3), r * pitch * paint.INCH], -1)
	h = paint.height({"bumps": {"size": size, "depth": depth}}, where, np.zeros(c.shape, int), np.ones(c.shape, bool))
	normal = np.stack([-np.gradient(h, pitch, axis=1), np.ones(c.shape), -np.gradient(h, pitch, axis=0)], -1)
	normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
	return smooth(np.clip(normal @ [math.sqrt(0.5), math.sqrt(0.5), 0.0], 0, None), 0.8)


def medians(results, low=-10.0, high=95.0):
	# The profile over every entry and edge, as each inch's median radius with
	# the spread between entries (each entry's own median first, so a long
	# trace weighs no more than a short one)
	rows = []
	for start in np.arange(low, high, BIN):
		per = []
		for result in results:
			for edge in result["profile"].values():
				r = [radius for s, radius, _ in edge if start <= s < start + BIN]
				if len(r) >= 3:
					per.append(float(np.median(r)))
		if per:
			rows.append((start + BIN / 2, float(np.median(per)), float(np.ptp(per)) if len(per) > 1 else 0.0, len(per)))
	return rows


def main():
	if "--stipple" in sys.argv:
		from PIL import Image
		args = sys.argv[sys.argv.index("--stipple") + 1 :]
		box, pitch = tuple(map(int, args[1:5])), float(args[5])
		with Image.open(args[0]) as image:
			srgb = np.asarray(image.crop(box).convert("RGB"), float) / 255
		linear = np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)
		spread, (down, across) = stipple(linear @ [0.2126, 0.7152, 0.0722], pitch)
		print(f"photo: spread {spread:.3f}, falls to 0.1 at {down:.3f} in down, {across:.3f} in across")
		for pair in args[6:]:
			size, depth = map(float, pair.split(":"))
			spread, (down, across) = stipple(bumped(size, depth, pitch), pitch)
			print(f"bumps {size} in, {depth} in deep: spread {spread:.3f}, falls to 0.1 at {down:.3f} in down, {across:.3f} in across")
		return
	catalogue = json.loads((HERE / "photos.json").read_text())["photos"]
	stored = HERE / "outlines.json"
	outlines = json.loads(stored.read_text()) if stored.exists() else {}
	if "--trace" in sys.argv:
		from PIL import Image
		Image.MAX_IMAGE_PIXELS = 80_000_000
		for name, entry in catalogue.items():
			box = entry["box"]
			with Image.open(HERE / "references" / entry["file"]) as image:
				pixels = np.asarray(image.crop(tuple(box)).convert("RGB"), float) / 255
			traced = trace(pixels, box, entry["edges"])
			outlines[name] = {edge: {str(x): y for x, y in rows.items()} for edge, rows in traced.items()}
			if "fins" in entry:
				outlines[name]["fins"] = {edge: follow(pixels, box, spec) for edge, spec in entry["fins"]["edges"].items()}
			rings = {mark: follow(pixels, box, spec["ring"]) for mark, spec in entry["marks"].items() if isinstance(spec, dict)}
			if rings:
				outlines[name]["rings"] = rings
			if "traces" in entry:
				outlines[name]["traces"] = {part: follow(pixels, box, spec) for part, spec in entry["traces"].items()}
			if "bands" in entry:
				outlines[name]["bands"] = {str(i): bands(pixels, box, traced["top"], entry["bands"]["span"], i) for i in entry["bands"]["insets"]}
			print(f"traced {name}: " + ", ".join(f"{edge} {len(rows)}" for edge, rows in outlines[name].items()))
		stored.write_text(json.dumps(outlines, indent=None, separators=(",", ":"), sort_keys=True) + "\n")
	results, measured = {}, []   # each bomb's results; every entry's (name, result)
	for name, entry in catalogue.items():
		if name not in outlines:
			print(f"{name}: not traced (run --trace)")
			continue
		bomb = entry.get("bomb", "blu111")   # the bomb the round is: its cited sizes scale the photo
		spec = facts()[bomb]
		diameter, spacing, span = spec["diameter"]["value"], spec["lugs"]["spacing"]["value"], spec["span"]["value"]
		result = measure(entry, outlines[name], diameter, spacing, span)
		results.setdefault(bomb, []).append(result)
		measured.append((name, result))
		print(f"{name}: {result['scale']['across']} px/in across, {result['scale']['along']} along (widths off their line by {result['straight']} px)")
		for mark, r in sorted(result["marks"].items(), key=lambda kv: kv[1]["station"]):
			print(f"    {mark:24s} station {r['station']:7.2f}  off {r['off']:6.2f}")
		if result["bands"]:
			print(f"    band edges at stations {', '.join(f'{s:.2f}' for s in result['bands'])} (the round turned {result['turn']} deg)")
		if result["turns"]:
			print("    turned at the photo's centre, by each ring: " + ", ".join(f"{k} {v} deg" for k, v in result["turns"].items()))
		if result["diameter"]:
			print(f"    the case's diameter over its parallel stretch: {result['diameter']} in")
		for part, rows in result.get("traces", {}).items():
			print(f"    {part} (station, off): " + " ".join(f"({s:.2f},{d:.2f})" for s, d in rows[:: max(1, len(rows) // 24)]))
			if not entry["traces"][part].get("dome"):
				continue
			centre, radius, rms = dome(rows)
			face = 2 * math.sqrt(radius * radius - centre * centre) if radius > abs(centre) else math.nan
			print(f"    {part} as a sphere on the axis: radius {radius:.2f} centred at {centre:.2f}, its tip at {centre - radius:.2f}, {face:.2f} across at the nose face (rms {rms:.3f}); nearest the axis {min(d for _, d in rows):.2f}")
	for bomb, rows in results.items():
		print(f"\n{bomb} profile: each inch's median radius over the entries and edges (spread between them, how many)")
		for middle, radius, spread, count in medians(rows):
			print(f"  {middle:6.1f}  {radius:5.2f}  ({spread:4.2f}, {count})")
	for name, result in measured:
		if "fins" not in result:
			continue
		fins = result["fins"]
		print(f"\n{name} fins: the opposite pair's mean on the axis at " + ", ".join(f"{k} {v['station']:.2f} (off {v['off']} px)" for k, v in fins["axis"].items()))
		for fin, row in fins.items():
			if fin == "axis":
				continue
			tip = row["tip"]
			print(f"  {fin}: tip leading {tip['leading']:.2f}, trailing {tip['trailing']:.2f} (chord {tip['trailing'] - tip['leading']:.2f})")
			for edge in ("leading", "trailing", "root"):
				if edge in row:
					e = row[edge]
					print(f"    {edge:8s} {e['angle']:6.2f} deg aft per span, at the axis {e['station']:6.2f}, rms {e['rms']} px, over {e['reach'][0]}-{e['reach'][1]} in off")
			if "root" in row:
				print("      root (station, off): " + " ".join(f"({s:.1f},{d:.2f})" for s, d in row["root"]["points"]))


if __name__ == "__main__":
	main()
