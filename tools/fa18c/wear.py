# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The wear on the reference jet's paint (layout.paint.wear), read off its
# photos laid on the skin (../verify/rectify.py, charts named right and left):
# how much lighter or darker each quarter inch is than the paint within a foot of
# it that faces the same way, each place off the photo that sees it best. Only the skin
# inside layout.paint.wear skin is read, plain paint in plain light: a wing's
# shadow, an edge or a light strip is no wear. What the build draws for itself
# is left out and filled from beside it: the markings, the stencils, the panel
# lines. So are the fittings standing on the skin and the names painted on it
# (without), which it does not carry. Where grain.py's sheet knows the skin, only
# what is broader than its marks is kept, so nothing is laid twice: run it first.
# build.py worn() lays it.
#
# usage: python3 -I wear.py LAID GRAIN.png OUT.png
#
# OUT.png: the right side above the left, SCALE pixels an inch, stations from
# FACTS wear.box running right on both; red the paint's brightness against
# that round it (level()), green how far out the skin read stands (inches of
# buttline), blue how far it is known (0 unseen, 255 read).
import json, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check  # noqa: E402

HERE = Path(__file__).resolve().parent
FINE, WIDE = 0.15, 12.0  # inches: the blur of what is kept, and of the paint it is held against
SPAN = 0.35              # the log brightness either side of the middle that red holds
CLEAR = 1.0              # inches left out round what the build draws itself
SHARPEST = 6             # how strongly the photo that sees a place best is preferred
TILT = 10.0              # degrees: how far the paint's tilt may be from what it is held against


def level(red):
	# The paint's brightness factor at a red value (0-255)
	return np.exp((np.asarray(red, float) - 128) / 127 * SPAN)


def red(factor):
	# And the red that holds a factor
	return np.clip(np.rint(np.log(factor) / SPAN * 127 + 128), 1, 255)


def blur(values, sigma):
	# A Gaussian along both axes, nothing past the edges
	reach = max(1, int(np.ceil(3 * sigma)))
	kernel = np.exp(-0.5 * (np.arange(-reach, reach + 1) / sigma) ** 2)
	kernel /= kernel.sum()
	size = 1 << int(np.ceil(np.log2(max(values.shape) + len(kernel))))
	spectrum = np.fft.rfft(kernel, size)
	for _ in range(2):
		out = np.fft.irfft(np.fft.rfft(values, size, axis=1) * spectrum, size, axis=1)
		values = out[:, reach:reach + values.shape[1]].T
	return values


def held(values, known, sigma):
	# The mean of the known values round each point, and how much of it is known
	weight = blur(known.astype(float), sigma)
	return blur(np.where(known > 0, np.nan_to_num(values), 0) * known, sigma) / np.maximum(weight, 1e-6), weight


def tilted(out, scale):
	# How far the skin leans back from upright, degrees, from how far out it
	# stands (rows from the top)
	smooth, _ = held(out, np.isfinite(out), scale)
	return np.degrees(np.arctan(np.gradient(smooth, axis=0) * scale))


def detail(grey, known, scale, tilt):
	# The log of the brightness against the paint's within a foot that leans as
	# it does, since the light on a curved side changes with its lean: seen
	# only where enough of that paint is known
	light = np.log(np.maximum(np.nan_to_num(grey, nan=1.0), 0.02))
	near, some = held(light, known, FINE * scale)
	level_ = np.nan_to_num(tilt) / TILT
	sums, weights = np.zeros(light.shape), np.zeros(light.shape)
	for step in range(int(np.floor(level_[known].min())), int(np.ceil(level_[known].max())) + 1):
		share = np.clip(1 - np.abs(level_ - step), 0, 1)
		mean, weight = held(light, known * share, WIDE * scale)
		sums += share * mean * weight
		weights += share * weight
	return near - sums / np.maximum(weights, 1e-6), known & (some > 0.5) & (weights > 0.06)


def plain(layout, sign, stations, heights):
	# Whether each pixel lies on the skin that is read (layout.paint.wear skin)
	out, face = np.zeros(stations.shape, bool), "right" if sign > 0 else "left"
	for piece in layout["paint"]["wear"]["skin"]:
		if face not in piece["faces"]:
			continue
		inside, points = np.zeros(stations.shape, bool), np.array(piece["points"], float)
		for (s0, w0), (s1, w1) in zip(points, np.roll(points, -1, 0)):
			across = (heights < w0) != (heights < w1)
			inside ^= across & (stations < s0 + (heights - w0) * (s1 - s0) / (w1 - w0 if w1 != w0 else 1.0))
		out |= inside
	return out


def drawn(layout, sign, stations, heights):
	# Whether each pixel lies on or beside what the build draws there itself,
	# a fitting, or a name it does not carry
	out = np.zeros(stations.shape, bool)
	face = "right" if sign > 0 else "left"

	def box(at, length, height):
		out[(np.abs(stations - at[0]) < length / 2 + CLEAR) & (np.abs(heights - at[1]) < height / 2 + CLEAR)] = True

	for spec in layout["markings"].values():
		if not isinstance(spec, dict) or "places" not in spec:
			continue
		for place in spec["places"]:
			if place["face"] != face:
				continue
			if spec["kind"] == "traced":
				corners = np.concatenate([np.array(ring, float) for shape in place["outlines"] for ring in shape])
				box((corners.min(0) + corners.max(0)) / 2, *np.ptp(corners, 0))
			else:
				ink = check.marking_ink(spec)
				box(place["at"], ink.shape[1] / check.MARKING, ink.shape[0] / check.MARKING)
	for spec in layout["stencils"].values():
		if isinstance(spec, dict):
			box(spec["at"], *spec["size"])
	for name in layout["paint"]["wear"]["without"]:
		if face in name["faces"]:
			box(name["at"], *name["size"])
	panels = layout["panels"]
	both = panels["mirrored"] + [line["points"] for line in panels["cast"] if line.get("mirror")]
	for line in panels["lines"] + [line["points"] for line in panels["cast"]] + both + [[(a, b, -c) for a, b, c in line] for line in both]:
		line = np.array(line, float)
		if (line[:, 2] * sign).mean() < 0:
			continue
		for a, b in zip(line, line[1:]):
			low, high = np.minimum(a, b)[:2] - CLEAR, np.maximum(a, b)[:2] + CLEAR
			near = (stations > low[0]) & (stations < high[0]) & (heights > low[1]) & (heights < high[1])
			along = b[:2] - a[:2]
			t = np.clip(((stations[near] - a[0]) * along[0] + (heights[near] - a[1]) * along[1]) / max(float(along @ along), 1e-9), 0, 1)
			out[near] |= np.hypot(stations[near] - a[0] - t * along[0], heights[near] - a[1] - t * along[1]) < CLEAR * 0.7
	return out


def broad(wear, grain, scale, spec):
	# The wear without what grain.py lays where its sheet knows the skin
	# (layout.paint.grain, `spec`): it holds each mark against the paint within
	# `wide` of it, so the wear keeps that paint alone, easing from one into the
	# other over an inch
	many = int(round(spec["scale"] / scale))
	rows, columns = wear.shape
	known = (grain[:rows * many, :columns * many] > 0).reshape(rows, many, columns, many).mean((1, 3))
	share = np.clip(blur(known, 0.5 * scale), 0, 1)
	return wear * (1 - share) + blur(wear, spec["wide"] * scale) * share


def side(folder, layout, sign, grain=None):
	# One side's wear, from its chart's photos: (wear, out, known), rows from
	# the top, and how alike each two photos read where both see the skin.
	# grain: grain.py's sheet of that side
	spec = layout["paint"]["wear"]
	scale, ((s0, s1), (w0, w1)) = spec["scale"], spec["box"]
	grid, place = json.loads((folder / "chart.json").read_text()), np.load(folder / "place.npy")
	wide, tall = int((s1 - s0) * scale), int((w1 - w0) * scale)
	stations, heights = np.meshgrid(s0 + (np.arange(wide) + 0.5) / scale, w1 - (np.arange(tall) + 0.5) / scale)
	origin, right, down = (np.array(grid[k], float) for k in ("origin", "right", "down"))
	# the chart's pixels under each of ours: its own grid is square to the side
	many = max(1, int(round(grid["scale"] / scale)))
	total, weight = np.zeros((tall, wide)), np.zeros((tall, wide))
	reads = {}

	def shrunk(values, at):
		# the chart's window as ours, the mean of the pixels known in each; at:
		# the window's top left on the chart
		sums, counts = np.zeros(tall * wide), np.zeros(tall * wide)
		rows, columns = np.nonzero(np.isfinite(values))
		points = origin + (columns + at[0])[:, None] * right + (rows + at[1])[:, None] * down
		x, y = np.floor((points[:, 0] - s0) * scale).astype(int), np.floor((w1 - points[:, 1]) * scale).astype(int)
		ok = (x >= 0) & (x < wide) & (y >= 0) & (y < tall)
		index = y[ok] * wide + x[ok]
		np.add.at(sums, index, values[rows[ok], columns[ok]])
		np.add.at(counts, index, 1)
		return np.where(counts > many * many / 2, sums / np.maximum(counts, 1), np.nan).reshape(tall, wide)

	out = np.abs(shrunk(place[..., 2].astype(float), (0, 0)))
	apart = drawn(layout, sign, stations, heights) | ~plain(layout, sign, stations, heights)
	tilt = tilted(np.where(out > 0, out, np.nan), scale)
	for path in sorted(folder.glob("*.npz")):
		if path.stem not in spec["photos"]:
			continue
		with np.load(path) as data:
			at = data["origin"]
			sharp = np.where((data["facing"] > spec["facing"]) & (data["reach"] > spec["reach"]), 1.0, np.nan)
			grey, face, fine = (shrunk(data[key].astype(float) * sharp, at) for key in ("grey", "facing", "reach"))
		known = np.isfinite(grey) & ~apart
		if not known.any():
			continue
		# clear of the edges of what the photo sees: a shadow's, another part's
		inside = blur(np.isfinite(grey).astype(float), 1.0 * scale) > 0.97
		if not (known & inside).any():
			continue
		value, seen = detail(grey, known & inside, scale, tilt)
		reads[path.stem] = np.where(seen, value, np.nan)
		# the photo that sees a place squarest and finest gives nearly all of
		# it, easing into the next: averaged, marks a pixel apart blurred each other
		part = np.where(seen, np.nan_to_num(face * np.minimum(fine, 3.0)) ** SHARPEST, 0)
		total += np.nan_to_num(value) * part
		weight += part
	known = weight > 0
	wear = np.where(known, total / np.maximum(weight, 1e-9), 0)
	# what was left out filled from beside it
	near, some = held(wear, known, 1.5 * scale)
	wear = np.where(known, wear, near * np.clip(some / 0.2, 0, 1))
	if grain is not None:
		wear = broad(wear, grain, scale, layout["paint"]["grain"])
	sure = np.clip(blur(known.astype(float), 2 * scale) * 2, 0, 1) * np.isfinite(out)
	names, alike = sorted(reads), {}
	for i, a in enumerate(names):
		for b in names[i + 1:]:
			both = np.isfinite(reads[a]) & np.isfinite(reads[b])
			if both.sum() > 2000:
				alike[f"{a} {b}"] = (int(both.sum()), float(np.corrcoef(reads[a][both], reads[b][both])[0, 1]))
	return wear, np.nan_to_num(out), sure, alike


def main():
	folder, target = Path(sys.argv[1]), Path(sys.argv[3])
	layout = json.loads((HERE / "facts.json").read_text())["layout"]
	from PIL import Image
	grain, sheets = np.asarray(Image.open(sys.argv[2])), []
	for name, sign, half in (("right", 1, grain[:len(grain) // 2]), ("left", -1, grain[len(grain) // 2:])):
		wear, out, sure, alike = side(folder / name, layout, sign, half)
		sheets.append(np.stack([red(np.exp(np.clip(wear, -SPAN, SPAN))), np.clip(np.rint(out), 0, 255), np.rint(sure * 255)], -1))
		print(f"{name}: {(sure > 0.5).mean():.2f} of its box read, the wear's spread {wear[sure > 0.5].std() if (sure > 0.5).any() else 0:.3f}")
		for pair, (count, value) in alike.items():
			print(f"  {pair}: {count} pixels both see, their correlation {value:.2f}")
	Image.fromarray(np.concatenate(sheets).astype(np.uint8)).save(target, optimize=True)


if __name__ == "__main__":
	main()
