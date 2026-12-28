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
import exterior  # noqa: E402
from cockpit import build  # noqa: E402
from cockpit import look  # noqa: E402

SIZE = (440, 330)
HEADS = ((0, 0, 0), (0, 0, 60), (0, 0, -60), (-150, 0, 0), (0, 130, 20), (0, -130, 20), (-120, 110, -30), (-120, -110, -30))      # the head's travel, guessed
VIEWS = [(yaw, pitch) for pitch in (-68, -20, 28) for yaw in range(-180, 180, 60)]


STATIONS, TURNS = np.arange(2360.0, 6011.0, 15.0), np.linspace(0, np.pi, 361)      # along the jet, and round a line in its middle
CENTRE, FLANK, KEEL = 640.0, 525.0, 100.0      # that line's height; below the canopy's foot, how wide and how low: the cockpit is closed long before


def table():
	# At each station and turn: how far out the skin stands, and how far round the canopy's own section that is
	reach, along = np.zeros((len(STATIONS), len(TURNS))), np.full((len(STATIONS), len(TURNS)), 1e4)
	with np.errstate(divide="ignore"):
		low = np.minimum(FLANK / np.maximum(np.sin(TURNS), 1e-9), np.where(np.cos(TURNS) < -1e-6, (KEEL - CENTRE) / np.minimum(np.cos(TURNS), -1e-6), 1e9))
	for i, s in enumerate(STATIONS):
		r = np.linspace(0, float(exterior.foot(s)), 200)
		p = exterior.on_spine(np.full(200, s), r)
		turn, out = np.arctan2(p[:, 1], p[:, 2] - CENTRE), np.hypot(p[:, 1], p[:, 2] - CENTRE)
		on = TURNS <= turn[-1]
		reach[i] = np.where(on, np.interp(TURNS, turn, out), low)
		along[i, on] = np.interp(TURNS[on], turn, r)
	return reach, along


REACH, ROUND = table()


def read(what, p):
	# A table's value at places, between its stations and turns
	i = np.clip((p[:, 0] - STATIONS[0]) / (STATIONS[1] - STATIONS[0]), 0, len(STATIONS) - 1.001)
	k = np.clip(np.arctan2(np.abs(p[:, 1]), p[:, 2] - CENTRE) / (TURNS[1] - TURNS[0]), 0, len(TURNS) - 1.001)
	a, b = i.astype(int), k.astype(int)
	u, v = i - a, k - b
	return (what[a, b] * (1 - u) + what[a + 1, b] * u) * (1 - v) + (what[a, b + 1] * (1 - u) + what[a + 1, b + 1] * u) * v


def outside(p):
	# Whether places lie outside the skin
	p = np.asarray(p, float).reshape(-1, 3)
	return (np.hypot(p[:, 1], p[:, 2] - CENTRE) >= read(REACH, p)) | (p[:, 0] < STATIONS[0]) | (p[:, 0] > STATIONS[-1])


def glazed(p, slack=10.0):
	# Whether places on the skin lie in one of the three panes, `slack` mm past their edges
	s, r = p[:, 0], read(ROUND, p)
	on = lambda first, last, low: (s > first(np.minimum(r, 750)) - slack) & (s < last(np.minimum(r, 750)) + slack) & (r < low + slack)
	screen = on(lambda v: 0 * v + 2360, exterior.SCREEN, exterior.foot(s) + exterior.LOW_SCREEN(s))
	return screen | on(exterior.FRONT, exterior.REAR, exterior.LOW_MAIN(s)) | on(exterior.PANE, exterior.LAST, exterior.LOW_REAR(s))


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
	# Where each line from the eye first leaves the skin: walked in steps, then halved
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


def by_glass(eye, way, end, back=500.0, step=3.0):
	# Whether a line leaves through a pane in the last stretch before where the table has it leave
	far = np.linalg.norm(end - eye)
	p = eye + way * np.arange(max(far - back, 0), far + step, step)[:, None]
	for q in p[p[:, 0] > 2360]:
		r = np.linspace(0, float(exterior.foot(q[0])), 200)
		skin = exterior.on_spine(np.full(200, q[0]), r)
		turn, own = np.arctan2(skin[:, 1], skin[:, 2] - CENTRE), np.arctan2(abs(q[1]), q[2] - CENTRE)
		if own <= turn[-1] and np.hypot(q[1], q[2] - CENTRE) >= np.interp(own, turn, np.hypot(skin[:, 1], skin[:, 2] - CENTRE)):      # out: by a pane?
			r, s = np.interp(own, turn, r), q[:1]
			low = lambda first, last, edge: float(first) - 10 < s[0] < float(last) + 10 and r < float(edge(s)[0]) + 10
			n = min(r, 750)
			return low(2360, exterior.SCREEN(n), lambda v: exterior.foot(v) + exterior.LOW_SCREEN(v)) or low(exterior.FRONT(n), exterior.REAR(n), exterior.LOW_MAIN) or low(exterior.PANE(n), exterior.LAST(n), exterior.LOW_REAR)
	return False


def leaks(where, paint, eye, yaw, pitch, wide=78.0):
	picture, bare = look.draw(where, paint, look.pinhole(eye, yaw, pitch, wide, SIZE), SIZE, eye=eye, bare=True)
	v, u = np.nonzero(bare)
	ways = lines(yaw, pitch, wide, u, v)
	at = leaves(np.asarray(eye, float), ways)
	bad = ~glazed(at)
	if bad.any():      # walked again finely: one that leaves low through a pane is soon over the sill beside it, and a long step misses that it was out
		at[bad] = leaves(np.asarray(eye, float), ways[bad], step=6.0)
		bad = ~glazed(at)
		few = np.nonzero(bad)[0][:300]      # and the last few against the skin's own section, which the table blurs where the windscreen comes to its point
		bad[few] = [not by_glass(np.asarray(eye, float), way, end) for way, end in zip(ways[few], at[few])]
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


if __name__ == "__main__":
	m = build.model()
	where, paint = look.triangles(m, ("pane",))
	folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
	total, places = 0, []
	for h, head in enumerate(HEADS if "--one" not in sys.argv else HEADS[:1]):
		eye = np.array(look.EYE) + head
		row = 0
		for yaw, pitch in VIEWS:
			picture, bad = leaks(where, paint, eye, yaw, pitch)
			row += len(bad)
			places.append(bad)
			if folder and h == 0:
				from PIL import Image
				Image.fromarray(picture).save(folder / f"sight-{pitch}-{yaw}.png")
		print(f"head {head}: {row} leaking lines of {len(VIEWS) * SIZE[0] * SIZE[1]}", flush=True)
		total += row
	p = np.concatenate(places)
	if len(p):      # where they leave, in boxes of 200 by 100 by 100 mm
		box, count = np.unique((np.round(p / [200, 100, 100]) * [200, 100, 100]).astype(int), axis=0, return_counts=True)
		for i in np.argsort(-count)[:14]:
			print("   at", box[i].tolist(), count[i])
	print("closed" if not total else f"NOT CLOSED: {total}")
	sys.exit(bool(total))
