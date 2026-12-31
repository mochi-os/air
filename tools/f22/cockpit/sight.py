# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# python3 sight.py [PICTURE_FOLDER]: is the cockpit closed? From the eye, over the head's travel, every sight line that
# meets nothing of the cockpit has to leave the skin through glass. One that would meet the skin's inside is a leak,
# drawn magenta, counted and placed. One that meets a face's back first, which the game leaves out, is drawn orange and
# counted too, and no part may stand outside the jet's skin. The same with the seat at the bottom and the top of its
# travel, the eye riding it. numpy and Pillow only.
import copy
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]
import canopy  # noqa: E402
from cockpit import build  # noqa: E402
from cockpit import kit  # noqa: E402
from cockpit import look  # noqa: E402
from cockpit import place  # noqa: E402
from cockpit import unseen  # noqa: E402

SIZE = (440, 330)
HEADS = ((0, 0, 0), (0, 0, 60), (0, 0, -60), (-150, 0, 0), (0, 130, 20), (0, -130, 20), (-120, 110, -30), (-120, -110, -30))      # the head's travel, guessed
VIEWS = [(yaw, pitch) for pitch in (-68, -20, 28) for yaw in range(-180, 180, 60)]


def inside(polygon, p):
	# Whether places lie in an outline
	q = np.asarray(polygon, float)
	odd = np.zeros(len(p), bool)
	for a, b in zip(q, np.roll(q, -1, 0)):
		with np.errstate(divide="ignore", invalid="ignore"):
			odd ^= ((a[1] > p[:, 1]) != (b[1] > p[:, 1])) & (p[:, 0] < (b[0] - a[0]) * (p[:, 1] - a[1]) / (b[1] - a[1]) + a[0])
	return odd


STATIONS, HEIGHTS = np.arange(88.0, 234.0, 0.25), np.arange(6.0, 64.0, 0.25)


def widths():
	# The jet's half width over a grid of stations and heights, inches: its upper skin and the canopy as one, and under its widest place that width
	out = np.zeros((len(STATIONS), len(HEIGHTS)))
	line, _ = place.SKIN.section(STATIONS)
	for i, h in enumerate(line):
		for a, b in zip(h[:-1], h[1:]):      # an edge at a time, its widest kept
			low, high = sorted((a[1], b[1]))
			k = np.nonzero((HEIGHTS >= low) & (HEIGHTS <= high))[0]
			if len(k) and high > low:
				out[i, k] = np.maximum(out[i, k], a[0] + (b[0] - a[0]) * (HEIGHTS[k] - a[1]) / (b[1] - a[1]))
		widest = h[h[:, 0].argmax()]
		out[i, HEIGHTS <= widest[1]] = widest[0]
	return out


WIDTHS = widths()
FEET = np.arange(96.0, 226.0, 0.25)
RIM = place.opening(FEET)[:, 1:]      # the canopy's foot at each, half width and height: its frame, which the exterior draws, closes from there to the glass
FOOT = np.column_stack([FEET, RIM[:, 1]])


def outside(p):
	# Whether places lie outside the skin
	q = p / kit.I
	i = np.clip(((q[:, 0] - STATIONS[0]) / 0.25).round().astype(int), 0, len(STATIONS) - 1)
	k = np.clip(((q[:, 2] - HEIGHTS[0]) / 0.25).round().astype(int), 0, len(HEIGHTS) - 1)
	return (np.abs(q[:, 1]) >= WIDTHS[i, k]) | (q[:, 0] < 90) | (q[:, 0] > 232) | (q[:, 2] > 62) | (q[:, 2] < 6)


def glazed(p):
	# Whether places on the skin lie in the canopy: over its foot; the grids are an eighth of an inch out at most, and the canopy's edge climbs an inch an inch behind the seat
	q = p / kit.I
	tip = (q[:, 0] >= 227) & (np.abs(q[:, 1]) < np.interp(q[:, 0], *np.transpose(canopy.FRAME)) + 0.4)      # its frame's pointed end, which closes itself: a grazing line's end is up to 0.4 in out along the grid, and shell.py's tuck covers 0.7
	return ((q[:, 2] > np.interp(q[:, 0], *FOOT.T) - 0.5) & (q[:, 0] > 94) & (q[:, 0] < 227)) | tip


def passed(eye, at, slack=0.02):
	# Whether lines had already left through the glass when they came down to its foot, on the foot itself and not the grid; slack in inches
	a, b = np.broadcast_to(np.asarray(eye, float) / kit.I, at.shape), at / kit.I
	low, high = np.zeros(len(b)), np.ones(len(b))
	for _ in range(30):
		middle = (low + high) / 2
		p = a + (b - a) * middle[:, None]
		over = p[:, 2] > np.interp(p[:, 0], FEET, RIM[:, 1])
		low, high = np.where(over, middle, low), np.where(over, high, middle)
	p = a + (b - a) * low[:, None]
	return np.interp(p[:, 0], FEET, RIM[:, 0]) - np.abs(p[:, 1]) < slack


def ahead(yaw, pitch, wide, u, v):
	# The way each pixel of a view looks, one long along the view's middle
	y, p = np.radians([yaw, pitch])
	middle = np.array([-np.cos(p) * np.cos(y), np.cos(p) * np.sin(y), np.sin(p)])
	right = np.array([np.sin(y), np.cos(y), 0.0])
	up = np.cross(right, middle)
	up *= np.sign(up[2])
	f = SIZE[0] / 2 / np.tan(np.radians(wide) / 2)
	return middle + (u - SIZE[0] / 2)[:, None] / f * right - (v - SIZE[1] / 2)[:, None] / f * up


def lines(yaw, pitch, wide, u, v):
	ways = ahead(yaw, pitch, wide, u, v)
	return ways / np.linalg.norm(ways, axis=1, keepdims=True)


def leaves(eye, ways, step=60.0, far=2600.0, start=100.0):
	# Where each line from the eye leaves the skin: walked in long steps, then halved
	eye = np.broadcast_to(eye, ways.shape)
	out = lambda t, k: outside(eye[k] + ways[k] * np.asarray(t)[..., None])
	high = np.full(len(ways), far)
	open_ = np.arange(len(ways))
	for t in np.arange(start, far, step):
		if not len(open_):
			break
		gone = out(np.full(len(open_), t), open_)
		high[open_[gone]] = t
		open_ = open_[~gone]
	low = np.maximum(high - step, 0)
	every = np.arange(len(ways))
	for _ in range(5):
		middle = (low + high) / 2
		gone = out(middle, every)
		low, high = np.where(gone, low, middle), np.where(gone, middle, high)
	return eye + ways * high[:, None]


def leaks(where, paint, eye, yaw, pitch, wide=78.0):
	see = look.pinhole(eye, yaw, pitch, wide, SIZE)
	picture, bare, shown = look.draw(where, paint, see, SIZE, eye=eye, bare=True)
	_, _, first = look.draw(where, paint, see, SIZE, bare=True)      # either side of every face
	back = shown > first + 0.6      # a face's back stands before what the game would draw there, mm
	alone = back & ~(np.roll(back, 1, 0) | np.roll(back, -1, 0) | np.roll(back, 1, 1) | np.roll(back, -1, 1))      # one pixel on an outline is the grid's
	back &= ~alone
	v, u = np.nonzero(bare)
	at = leaves(np.asarray(eye, float), lines(yaw, pitch, wide, u, v))
	bad = ~glazed(at)
	bad[bad] = ~passed(eye, at[bad])      # the grid is a quarter inch out along the glass's foot
	picture[v[bad], u[bad]] = (255, 0, 255)
	picture[back] = (255, 160, 0)
	v, u = np.nonzero(back)
	return picture, at[bad], np.asarray(eye, float) + ahead(yaw, pitch, wide, u, v) * first[back][:, None]


def through(where, paint, at, target, wide=16.0):
	# The same from outside, looking in: what enters by the glass and meets nothing has to leave by the glass
	at, target = np.asarray(at, float), np.asarray(target, float)
	d = target - at
	yaw, pitch = np.degrees(np.arctan2(d[1], -d[0])), np.degrees(np.arctan2(d[2], np.hypot(d[0], d[1])))
	picture, bare, _ = look.draw(where, paint, look.pinhole(at, yaw, pitch, wide, SIZE), SIZE, eye=at, bare=True)
	v, u = np.nonzero(bare)
	ways = lines(yaw, pitch, wide, u, v)
	low, high = np.full(len(ways), np.linalg.norm(d) - 1900), np.full(len(ways), np.nan)
	for t in np.arange(np.linalg.norm(d) - 1900, np.linalg.norm(d) + 1900, 30.0):      # the first step inside the skin
		new = np.isnan(high) & ~outside(at + ways * t)
		high[new], low[new] = t, t - 30
	k = np.nonzero(~np.isnan(high))[0]
	for _ in range(6):
		middle = (low[k] + high[k]) / 2
		out = outside(at + ways[k] * middle[:, None])
		low[k], high[k] = np.where(out, middle, low[k]), np.where(out, high[k], middle)
	enters = at + ways[k] * high[k][:, None]
	k, enters = k[glazed(enters)], enters[glazed(enters)]
	ends = leaves(enters + ways[k] * 2, ways[k], start=0.0)
	bad = ~glazed(ends) & (np.linalg.norm(ends - enters, axis=1) > 25)
	picture[v[k[bad]], u[k[bad]]] = (255, 0, 255)
	return picture, ends[bad]


def standing(m, least=0.0):
	# How far each part stands outside the jet's skin, inches, by island
	out = {}
	for node, part in m.parts.items():
		v = np.asarray(part.vertices, float) / kit.I
		over = np.abs(v[:, 1]) - place.wide(v[:, 0], v[:, 2])
		for face, island in zip(part.faces, part.islands):
			o = float(over[list(face)].max())
			if o > max(least, out.get(f"{node}/{island}", least)):
				out[f"{node}/{island}"] = o
	return out


def seated(m, at):
	# The cockpit with its seat `at` along its travel, -1 to 1, and how far that carries the eye
	out, values = copy.copy(m), {"seat_bucket": at}
	out.parts = {name: copy.copy(part) for name, part in m.parts.items()}
	for name, part in out.parts.items():
		part.vertices = unseen.posed(m, name, np.asarray(part.vertices, float), values | {n: j.get("built", 0.0) for n, j in m.joints.items() if n != "seat_bucket"})
	out.legends = []      # they lie where the seat rests, and close nothing
	return out, unseen.posed(m, "seat_bucket", np.zeros((1, 3)), values)[0]


def boxes(p):
	# Where places lie, in boxes of 200 by 100 by 100 mm, the fullest first
	box, count = np.unique((np.round(p / [200, 100, 100]) * [200, 100, 100]).astype(int), axis=0, return_counts=True)
	for i in np.argsort(-count)[:14]:
		print("   at", box[i].tolist(), count[i])


if __name__ == "__main__":
	m = build.model()
	out = standing(m)
	for name, by in sorted(out.items(), key=lambda q: -q[1])[:20]:
		print(f"outside the skin by {by:.2f} in: {name}")
	folder = Path(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] != "--one" else None
	total, turned, places, backs = 0, 0, [], []
	heads = [(0, h) for h in HEADS] + [(at, h) for at in (-1, 1) for h in HEADS if abs(h[2]) < 60]
	stood = None
	for h, (at, head) in enumerate(heads if "--one" not in sys.argv else heads[:1]):
		if at != stood:
			posed, carried = seated(m, at) if at else (m, np.zeros(3))
			(where, paint), stood = look.triangles(posed, ("pane",)), at
		eye = np.array(look.EYE) + carried + head
		row = other = 0
		for yaw, pitch in VIEWS:
			picture, bad, back = leaks(where, paint, eye, yaw, pitch)
			row, other = row + len(bad), other + len(back)
			places.append(bad)
			backs.append(back)
			if folder and h == 0:
				from PIL import Image
				Image.fromarray(picture).save(folder / f"sight-{pitch}-{yaw}.png")
		print(f"seat {at}, head {head}: {row} leaking lines and {other} that meet a face's back, of {len(VIEWS) * SIZE[0] * SIZE[1]}", flush=True)
		total, turned = total + row, turned + other
	for p in (np.concatenate(places), np.concatenate(backs)):
		if len(p):
			boxes(p)
	print("closed" if not total and not turned and not out else "OPEN")
	sys.exit(bool(total or turned or out))
