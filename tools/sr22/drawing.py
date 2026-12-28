# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Reads the SR22's outlines off the three-view in its flight manual
# (44765-001, figure 1-1, page 14 of the file), a vector drawing, and writes
# them at full size in inches: FS (fuselage station, growing aft, the firewall
# at 100), WL (waterline, up, the propeller's axis at 100) and BL (buttline,
# starboard positive).
#
# Every area a line closes off (a window, a door, a flap) comes out as its own
# outline, laid along the middle of the drawn line. The side view is placed by
# its printed length and the front view by its printed span; their heights over
# the propeller's axis then agree within 0.7 in at the roof, belly, fin top and
# tailplane. Their landing gear does not: the side view's wheels stand 6.6 in
# lower, so the gear's height comes from photos (facts.json).
#
# usage: python3 -I drawing.py [OUT.json] [--sheet FOLDER]   (needs pdftoppm)
import json, math, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
MANUAL = HERE / "references" / "documents" / "44765-001-sr22-g7-afm.pdf"
PAGE, DOTS = 14, 1200
POINT = DOTS / 72  # dots in a point of the page

# each view's window on the page, in points: left, top, width, height
VIEWS = {"side": (90, 60, 230, 120), "plan": (40, 185, 304, 230), "front": (40, 420, 304, 110)}
SPAN, LENGTH = 459.6, 312.0  # printed: 38.3 ft, 26.0 ft
FIREWALL = 100.0


def render(view):
	left, top, width, height = VIEWS[view]
	with tempfile.TemporaryDirectory() as folder:
		box = [str(round(v * POINT)) for v in (left, top, width, height)]
		subprocess.run(["pdftoppm", "-cropbox", "-r", str(DOTS), "-f", str(PAGE), "-l", str(PAGE), "-gray", "-x", box[0], "-y", box[1], "-W", box[2], "-H", box[3], str(MANUAL), folder + "/view"], check=True)
		return np.array(Image.open(next(Path(folder).glob("view*")))) < 128


def regions(ink, least):
	"""Label the areas no ink covers: rows cut into runs, runs that touch joined."""
	parent, rows = [], []

	def root(i):
		while parent[i] != i:
			parent[i] = parent[parent[i]]
			i = parent[i]
		return i

	before = []
	for y in range(ink.shape[0]):
		edges = np.flatnonzero(np.diff(np.concatenate(([1], ink[y].view(np.uint8), [1]))))
		runs = [(int(a), int(b), len(parent) + n) for n, (a, b) in enumerate(zip(edges[::2], edges[1::2], strict=True))]
		parent.extend(r[2] for r in runs)
		i = 0
		for a, b, label in runs:
			while i < len(before) and before[i][1] <= a:
				i += 1
			j = i
			while j < len(before) and before[j][0] < b:
				parent[root(label)] = root(before[j][2])
				j += 1
		rows.append(runs)
		before = runs
	found = {}
	for y, runs in enumerate(rows):
		for a, b, label in runs:
			found.setdefault(root(label), []).append((y, a, b))
	return [r for r in found.values() if sum(b - a for _, a, b in r) >= least]


def outline(region, half):
	"""The region grown by half a line's width, then its outer edge as a closed path of dots."""
	pad = half + 2
	y0, x0 = min(r[0] for r in region) - pad, min(r[1] for r in region) - pad
	mask = np.zeros((max(r[0] for r in region) - y0 + pad + 1, max(r[2] for r in region) - x0 + pad), bool)
	for y, a, b in region:
		mask[y - y0, a - x0 : b - x0] = True
	grown = mask.copy()
	for dy in range(-half, half + 1):
		reach = int(math.sqrt(half * half - dy * dy))
		for dx in range(-reach, reach + 1):
			grown |= np.roll(np.roll(mask, dy, 0), dx, 1)
	# walk the edge between dots, the region kept on the right
	y = int(np.flatnonzero(grown.any(1))[0])
	x = int(np.flatnonzero(grown[y])[0])
	start, heading, at, path = (x, y), 0, (x, y), []
	steps = [(1, 0), (0, 1), (-1, 0), (0, -1)]
	inside = lambda a, b: bool(grown[b, a])
	while True:
		path.append((at[0] + x0, at[1] + y0))
		ax, ay = at
		ahead = {0: ((ax, ay - 1), (ax, ay)), 1: ((ax, ay), (ax - 1, ay)), 2: ((ax - 1, ay), (ax - 1, ay - 1)), 3: ((ax - 1, ay - 1), (ax, ay - 1))}[heading]
		if inside(*ahead[0]):
			heading = (heading + 3) % 4
		elif not inside(*ahead[1]):
			heading = (heading + 1) % 4
			path.pop()
			if at == start and heading == 0 and path:
				break
			continue
		at = (at[0] + steps[heading][0], at[1] + steps[heading][1])
		if at == start:
			break
	return path


def simplify(points, slack, window=9):
	"""A closed path of single-dot steps as few straight runs: a knot at each step's middle, averaged over
	the steps around it, then Douglas and Peucker's reduction."""
	points = np.asarray(points, float)
	points = (points + np.roll(points, -1, 0)) / 2
	points = sum(np.roll(points, k, 0) for k in range(-(window // 2), window // 2 + 1)) / window
	far = int(np.argmax(np.hypot(*(points - points[0]).T)))
	keep = {0, far, len(points)}
	closed = np.vstack([points, points[:1]])
	stack = [(0, far), (far, len(points))]
	while stack:
		a, b = stack.pop()
		if b - a < 2:
			continue
		p, d = closed[a], closed[b] - closed[a]
		run = np.hypot(*d) or 1.0
		off = np.abs(d[0] * (closed[a + 1 : b, 1] - p[1]) - d[1] * (closed[a + 1 : b, 0] - p[0])) / run
		k = int(np.argmax(off))
		if off[k] > slack:
			keep.add(a + 1 + k)
			stack += [(a, a + 1 + k), (a + 1 + k, b)]
	return closed[sorted(keep - {len(points)})]


# where each view's own marks stand on the page, in points
MIDDLE, FIRE = 191.58, 246.3  # plan: the centreline, the firewall's line
NOSE, TAIL, AXIS = 94.2, 281.04, 143.28  # side: the spinner's tip, the rudder's top corner, the propeller's axis
FRONT_AXIS = 489.84  # front: the cowl's split line, at the propeller's axis
TIP = 37.5  # FS of the spinner's tip, from the plan

ALONG, ACROSS, SIDE = LENGTH / 197.76, SPAN / 288.2, LENGTH / (TAIL - NOSE)  # inches a point
FRAMES = {
	"side": lambda x, y: (TIP + (x - NOSE) * SIDE, 100 + (AXIS - y) * SIDE),  # FS, WL
	"plan": lambda x, y: (FIREWALL + (y - FIRE) * ALONG, (x - MIDDLE) * ACROSS),  # FS, BL
	"front": lambda x, y: ((MIDDLE - x) * ACROSS, 100 + (FRONT_AXIS - y) * ACROSS),  # BL, WL: starboard on the page's left
}

# a point inside each area, in its view's own inches
NAMES = {
	"side": {
		"fuselage": (240, 105), "cowl_upper": (75, 104), "cowl_lower": (75, 88), "spinner": (45, 100), "door": (140, 99),
		"windscreen_side": (118, 118), "window_door": (150, 118), "window_rear": (185, 116), "door_baggage": (207, 99),
		"cover_parachute": (217, 125), "rudder": (335, 125), "rudder_foot": (325, 97), "fin_cap": (345, 162.5),
		"wing_tip": (150, 96), "root": (150, 85), "leg_main": (155, 72), "pant_main": (155, 57), "tyre_main": (155, 52),
		"leg_nose": (73, 74), "pant_nose": (75, 57), "tyre_nose": (75, 52), "duct_lower": (92, 79),
	},
	"plan": {
		"cowl": (85, 15), "windscreen": (115, 8), "scuttle": (102, 20), "door_port": (150, -10), "door_starboard": (150, 10),
		"window_door_starboard": (150, 22), "window_rear_starboard": (185, 22), "root_starboard": (150, 27),
		"roof": (150, 1.5), "cover_parachute": (217, 5), "fin": (310, 1.2), "spinner": (46, 3),
		"wing_starboard": (150, 90), "flap_starboard": (180, 80), "aileron_starboard": (167, 170), "tip_starboard": (152, 222),
		"tailplane_starboard": (302, 40), "elevator_starboard": (315, 40), "inlet_starboard": (58, 13), "door_oil": (79, -9),
		"step_starboard": (120, 26.5),
	},
	"front": {
		"roof": (-10, 132), "windscreen": (-15, 118), "cowl": (-15, 108), "inlet": (-13, 100), "fin": (0, 150),
		"pant_main": (-62, 65), "leg_main": (-50, 74.5), "pant_nose": (-2, 62), "tailplane": (-60, 106), "blade": (0, 125),
	},
}


def within(path, x, y):
	hit = False
	for (ax, ay), (bx, by) in zip(path, np.roll(path, -1, 0), strict=True):
		if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
			hit = not hit
	return hit


def main():
	arguments = [a for n, a in enumerate(sys.argv[1:], 1) if not a.startswith("--") and sys.argv[n - 1] != "--sheet"]
	folder = Path(sys.argv[sys.argv.index("--sheet") + 1]) if "--sheet" in sys.argv else None
	out = {"about": "Written by drawing.py from the flight manual's three-view. Inches: side FS, WL; plan FS, BL; front BL, WL."}
	missing = []
	with ThreadPoolExecutor() as pool:
		inks = dict(zip(VIEWS, pool.map(render, VIEWS), strict=True))
	for view, (left, top, _, _) in VIEWS.items():
		ink = inks[view]
		if view != "side":  # the centreline breaks every line it crosses: close them on it
			middle = round((MIDDLE - left) * POINT)
			ink[:, middle - 1 : middle + 1] = True
			gap = ink[:, middle - 9 : middle + 9]
			gap[:] |= (gap[:, :1] & True) | (gap[:, -1:] & True)
		found = []
		for region in regions(ink, 60):
			height, width = region[-1][0] - region[0][0], max(r[2] for r in region) - min(r[1] for r in region)
			if width > ink.shape[1] * 0.45 and height > ink.shape[0] * 0.95:
				continue  # the page round the drawing
			found.append((sum(b - a for _, a, b in region), simplify(outline(region, 5), 0.7)))
		found.sort(key=lambda r: r[0])
		out[view] = {}
		for name, (a, b) in NAMES[view].items():
			for area, path in found:
				points = np.array([FRAMES[view](left + x / POINT, top + y / POINT) for x, y in path])
				if within(points, a, b):
					out[view][name] = [[round(float(u), 2), round(float(v), 2)] for u, v in points]
					break
			else:
				missing.append(f"{view} {name}")
		if folder:
			folder.mkdir(parents=True, exist_ok=True)
			sheet = Image.fromarray(np.where(ink, 170, 255).astype(np.uint8)).convert("RGB")
			draw = ImageDraw.Draw(sheet)
			for n, (name, seed) in enumerate(NAMES[view].items()):
				if name not in out[view]:
					continue
				path = next(p for _, p in found if within(np.array([FRAMES[view](left + x / POINT, top + y / POINT) for x, y in p]), *seed))
				points = [tuple(map(float, q)) for q in path]
				draw.line(points + points[:1], fill=[(220, 0, 0), (0, 0, 220), (0, 140, 0)][n % 3], width=3)
				draw.text(tuple(np.mean(points, 0)), name, fill=(0, 0, 0), font_size=22, anchor="mm")
			sheet.save(folder / f"{view}.png")
	for view in VIEWS:
		for name, points in out[view].items():
			lo, hi = np.min(points, 0), np.max(points, 0)
			print(f"{view:6}{name:24}{lo[0]:8.1f} to {hi[0]:6.1f}{lo[1]:9.1f} to {hi[1]:6.1f}")
	if missing:
		sys.exit("not found: " + ", ".join(missing))
	if arguments:
		Path(arguments[0]).write_text(json.dumps(out, separators=(",", ":")) + "\n")


if __name__ == "__main__":
	main()
