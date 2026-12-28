# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# python3 sight.py [PICTURE_FOLDER]: is the cockpit closed? From the eye, over the head's travel, every sight line that
# meets nothing of the cockpit has to leave the skin through glass. One that would meet the skin's inside is a leak,
# drawn magenta, counted and placed. numpy and Pillow only.
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]
import airframe  # noqa: E402
from cockpit import build  # noqa: E402
from cockpit import kit  # noqa: E402
from cockpit import look  # noqa: E402

SIZE = (440, 330)
HEADS = ((0, 0, 0), (0, 0, 60), (0, 0, -60), (-150, 0, 0), (0, 130, 20), (0, -130, 20), (-120, 110, -30), (-120, -110, -30))      # the head's travel, guessed
ENDS = (-1, 1)      # the seat at the bottom and top of its rails, with the head riding on it
RIDING = ((0, 0, 0), (-150, 0, 0), (0, 130, 20), (0, -130, 20))
VIEWS = [(yaw, pitch) for pitch in (-68, -20, 28) for yaw in range(-180, 180, 60)]


def inside(polygon, p):
	# Whether places lie in an outline
	q = np.asarray(polygon, float)
	odd = np.zeros(len(p), bool)
	for a, b in zip(q, np.roll(q, -1, 0)):
		with np.errstate(divide="ignore", invalid="ignore"):
			odd ^= ((a[1] > p[:, 1]) != (b[1] > p[:, 1])) & (p[:, 0] < (b[0] - a[0]) * (p[:, 1] - a[1]) / (b[1] - a[1]) + a[0])
	return odd


STATIONS, HEIGHTS = np.arange(86.0, 236.0, 1.0), np.arange(82.0, 146.0, 0.5)


def widths():
	# The jet's half width over a grid of stations and heights, inches: the body's, and the canopy's over it
	out = np.zeros((len(STATIONS), len(HEIGHTS)))
	for name in ("nose", "glass"):
		for i, h in enumerate(airframe.Skin(name).half(STATIONS)):
			for a, b in zip(h[:-1], h[1:]):      # an edge at a time, its widest kept
				low, high = sorted((a[1], b[1]))
				k = np.nonzero((HEIGHTS >= low) & (HEIGHTS <= high))[0]
				if len(k) and high > low:
					out[i, k] = np.maximum(out[i, k], a[0] + (b[0] - a[0]) * (HEIGHTS[k] - a[1]) / (b[1] - a[1]))
	return out


WIDTHS = widths()
FEET = np.arange(90.0, 226.0, 0.25)
RIM = np.asarray(airframe.Skin("glass").half(FEET))[:, 0]      # the glass's foot at each: its half width and its height
FOOT = np.column_stack([FEET, RIM[:, 1]])


def outside(p):
	# Whether places lie outside the skin
	q = p / kit.I
	i = np.clip((q[:, 0] - STATIONS[0]).round().astype(int), 0, len(STATIONS) - 1)
	k = np.clip(((q[:, 2] - HEIGHTS[0]) / 0.5).round().astype(int), 0, len(HEIGHTS) - 1)
	return (np.abs(q[:, 1]) >= WIDTHS[i, k]) | (q[:, 0] < 90) | (q[:, 0] > 226) | (q[:, 2] > 145) | (q[:, 2] < 83)


def glazed(p):
	# Whether places on the skin lie in the canopy's glass: over its foot, which its frame's rail hides from inside; the grid of heights is 0.25 in out at most
	q = p / kit.I
	return (q[:, 2] > np.interp(q[:, 0], *FOOT.T) - 0.85) & (q[:, 0] > 90) & (q[:, 0] < 226)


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


def lines(yaw, pitch, wide, u, v):
	# The way each pixel of a view looks
	y, p = np.radians([yaw, pitch])
	ahead = np.array([-np.cos(p) * np.cos(y), np.cos(p) * np.sin(y), np.sin(p)])
	right = np.array([np.sin(y), np.cos(y), 0.0])
	up = np.cross(right, ahead)
	up *= np.sign(up[2])
	f = SIZE[0] / 2 / np.tan(np.radians(wide) / 2)
	ways = ahead + (u - SIZE[0] / 2)[:, None] / f * right - (v - SIZE[1] / 2)[:, None] / f * up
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
	picture, bare = look.draw(where, paint, look.pinhole(eye, yaw, pitch, wide, SIZE), SIZE, eye=eye, bare=True)
	v, u = np.nonzero(bare)
	at = leaves(np.asarray(eye, float), lines(yaw, pitch, wide, u, v))
	bad = ~glazed(at)
	bad[bad] = ~passed(eye, at[bad])      # the grid is a quarter inch out along the glass's foot
	picture[v[bad], u[bad]] = (255, 0, 255)
	return picture, at[bad]


def through(where, paint, at, target, wide=16.0):
	# The same from outside, looking in: what enters by the glass and meets nothing has to leave by the glass
	at, target = np.asarray(at, float), np.asarray(target, float)
	d = target - at
	yaw, pitch = np.degrees(np.arctan2(d[1], -d[0])), np.degrees(np.arctan2(d[2], np.hypot(d[0], d[1])))
	picture, bare = look.draw(where, paint, look.pinhole(at, yaw, pitch, wide, SIZE), SIZE, eye=at, bare=True)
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


def ridden(m, share):
	# The cockpit with its seat moved along its rails, and how far that is: millimetres
	j = m.joints["seat_bucket"]
	by = np.asarray(j["axis"], float) / np.linalg.norm(j["axis"]) * np.interp(share, *np.array(j["keys"], float).T)
	for node, part in m.parts.items():
		if node == "seat_bucket" or m.joints.get(node, {}).get("parent") == "seat_bucket":
			part.vertices = [np.asarray(v, float) + by for v in part.vertices]
	return m, by


if __name__ == "__main__":
	drawn = {0: (look.triangles(build.model(), ("pane",)), np.zeros(3))}
	for share in ENDS if "--one" not in sys.argv else ():
		m, by = ridden(build.model(), share)
		drawn[share] = look.triangles(m, ("pane",)), by
	folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
	total, places = 0, []
	stands = [(0, head) for head in (HEADS if "--one" not in sys.argv else HEADS[:1])] + [(share, head) for share in ENDS if share in drawn for head in RIDING]
	for h, (share, head) in enumerate(stands):
		(where, paint), by = drawn[share]
		eye = np.array(look.EYE) + head + by
		row = 0
		for yaw, pitch in VIEWS:
			picture, bad = leaks(where, paint, eye, yaw, pitch)
			row += len(bad)
			places.append(bad)
			if folder and h == 0:
				from PIL import Image
				Image.fromarray(picture).save(folder / f"sight-{pitch}-{yaw}.png")
		print(f"{('', 'seat up, ', 'seat down, ')[share]}head {head}: {row} leaking lines of {len(VIEWS) * SIZE[0] * SIZE[1]}", flush=True)
		total += row
	p = np.concatenate(places)
	if len(p):      # where they leave, in boxes of 200 by 100 by 100 mm
		box, count = np.unique((np.round(p / [200, 100, 100]) * [200, 100, 100]).astype(int), axis=0, return_counts=True)
		for i in np.argsort(-count)[:14]:
			print("   at", box[i].tolist(), count[i])
	print("closed" if not total else f"NOT CLOSED: {total}")
	sys.exit(bool(total))
