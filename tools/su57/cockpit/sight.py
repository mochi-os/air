# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# python3 sight.py [PICTURE_FOLDER] [--one | --part K/N]: is the cockpit closed? (--part: the Kth of N shares, to run side by side) From the eye, over the head's travel, every sight line that
# meets nothing of the cockpit has to leave the skin through glass. One that would meet the skin's inside is a leak,
# drawn magenta, counted and placed. A panel whose face lies under the lining round it is a fault too, and so is a lamp the
# pilot cannot see, or a closed cover a click would pass through to what it holds. numpy and Pillow only.
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]
from cockpit import build  # noqa: E402
from cockpit import look  # noqa: E402
from cockpit import panels  # noqa: E402
from cockpit import shell  # noqa: E402

SIZE = (440, 330)
HEADS = ((0, 0, 0), (0, 0, 60), (0, 0, -60), (-150, 0, 0), (0, 130, 20), (0, -130, 20), (-120, 110, -30), (-120, -110, -30))      # the head's travel, guessed
OUTSIDE = [((2950, 0, 800), a, e) for e in (30, 65) for a in range(0, 360, 60)] + [((4500, 0, 1000), a, e) for e in (30, 65) for a in range(0, 360, 60)]      # where a look from outside points, and from which way
SLIT = 10      # lines of a look from outside that may slip through, 1.5 cm2 of what it sees: the linings stand a millimetre inside the skin, and end on they show it
RESTING, LEANT = 0.6, 0.9      # the share of a lamp's face that the eye at rest has to see, and that some lean of the head has to, its cover raised
LININGS = ("wall", "floor", "footwell", "bulkhead", "deck", "sill", "arch", "pillar", "console")
VIEWS = [(yaw, pitch) for pitch in (-68, -20, 28) for yaw in range(-180, 180, 60)]


def inside(polygon, p):
	# Whether places lie in an outline
	q = np.asarray(polygon, float)
	odd = np.zeros(len(p), bool)
	for a, b in zip(q, np.roll(q, -1, 0)):
		with np.errstate(divide="ignore", invalid="ignore"):
			odd ^= ((a[1] > p[:, 1]) != (b[1] > p[:, 1])) & (p[:, 0] < (b[0] - a[0]) * (p[:, 1] - a[1]) / (b[1] - a[1]) + a[0])
	return odd


def outside(p):
	# Whether places lie outside the skin
	y, z = np.abs(p[:, 1]), p[:, 2] - shell.CENTRE
	return (np.hypot(y, z) > shell.reach(p[:, 0], np.arctan2(y, z))) | (p[:, 0] < 2410) | (p[:, 0] > 5590)


def glazed(p):
	# Whether places on the skin lie in the windscreen or the canopy's glass, seen from the side
	side, canopy = p[:, [0, 2]] / 1000, shell.FACTS["body"]["canopy"]
	return inside(canopy["windscreen"], side) | inside(canopy["glass"], side)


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
	before = ends - ways[k] * 25
	y, z = np.abs(before[:, 1]), before[:, 2] - shell.CENTRE
	bad &= shell.reach(before[:, 0], np.arctan2(y, z)) - np.hypot(y, z) > 5      # else it runs along the skin, between it and the lining 2 to 3 mm inside it
	picture[v[k[bad]], u[k[bad]]] = (255, 0, 255)
	return picture, ends[bad]


def buried(m, step=12.0):
	# The panels whose faces lie under the linings, a tenth of the face, or anything set on it under them or another panel: (name, share of its
	# face, how deep at the worst, what is covered). What passes 40 mm over one stands clear of it
	part, faces, owner = m.part("fixed"), [], []
	v = np.array(part.vertices)
	for k, f in enumerate(part.faces):
		word = str(part.islands[k]).split(".")[0]
		if word in LININGS or word in panels.FACTS:
			faces += [(v[f[0]], v[f[i]], v[f[i + 1]]) for i in range(1, len(f) - 1)]
			owner += [word] * (len(f) - 2)
	owner, every = np.array(owner), np.moveaxis(np.array(faces), 1, 0)
	lining = np.isin(owner, LININGS)
	found = []
	for name, spec in panels.FACTS.items():
		if not isinstance(spec, dict) or "outline" not in spec:
			continue
		f, q = panels.face(spec), np.asarray(spec["outline"], float)
		a, b, c = every[:, owner != name]
		u, w = (g.ravel() for g in np.meshgrid(*(np.arange(q[:, i].min() + 4, q[:, i].max() - 3, step) for i in (0, 1))))
		keep = inside(q, np.stack([u, w], 1))
		number = lambda *x: all(isinstance(v, (int, float)) for v in x)
		set_ = [(row[1], *row[2:4]) for row in spec.get("parts", []) if len(row) > 3 and isinstance(row[1], str) and number(*row[2:4])]
		set_ += [(row[0], *row[1:3]) for row in spec.get("parts", []) if len(row) > 2 and number(*row[1:3])]
		p, d = f.at(np.concatenate([u[keep], [x[1] for x in set_]]), np.concatenate([w[keep], [x[2] for x in set_]])), f.normal
		n = np.cross(b - a, c - a)
		slope = n @ d
		deep = np.zeros(len(p))
		level = np.abs(slope) < 1e-6
		for i, at in enumerate(p):
			t = np.where(level, -1.0, np.einsum("ij,ij->i", a - at, n) / np.where(level, 1.0, slope))
			h = at + t[:, None] * d
			hit = (t > 0) & (t < 40) & (lining[owner != name] | (i >= keep.sum()))
			for s, e in ((a, b), (b, c), (c, a)):
				hit &= np.einsum("ij,ij->i", np.cross(e - s, h - s), n) >= 0
			deep[i] = t[hit].max() if hit.any() else 0
		face, under = deep[:keep.sum()], [x[0] for x, k in zip(set_, deep[keep.sum():]) if k > 0]
		if (face > 0).mean() > 0.1 or under:
			found.append((name, float((face > 0).mean()), float(deep.max()), under))
	return found


def covered(m, near=40.0):
	# The legends something fixed lies over: (what they say or where they stand, share of the strokes under it, how deep, mm)
	part = m.part("fixed")
	v = np.array(part.vertices)
	a, b, c = np.moveaxis(np.array([(v[f[0]], v[f[i]], v[f[i + 1]]) for f in part.faces for i in range(1, len(f) - 1)]), 1, 0)
	middle, reach = (a + b + c) / 3, np.max([np.linalg.norm(x - (a + b + c) / 3, axis=1) for x in (a, b, c)], axis=0)
	n, found = np.cross(b - a, c - a), []
	for legend in m.legends:
		if (legend["joint"] or "fixed") != "fixed":
			continue
		at, right, up = (np.asarray(legend[k], float) for k in ("at", "right", "up"))
		q = np.concatenate([(line[:-1] + line[1:]) / 2 for line in legend["strokes"] if len(line) > 1]) * legend["height"]
		p, d = at + q[:, :1] * right + q[:, 1:] * up, np.cross(right, up)
		by = np.linalg.norm(p.mean(0) + d * near / 2 - middle, axis=1) < reach + near / 2 + np.linalg.norm(p - p.mean(0), axis=1).max()
		by &= np.abs(n @ d) > 1e-6
		A, B, C, N = a[by], b[by], c[by], n[by]
		deep = np.zeros(len(p))
		for i, x in enumerate(p):
			t = np.einsum("ij,ij->i", A - x, N) / (N @ d)
			h, hit = x + t[:, None] * d, (t > 0) & (t < near)
			for s, e in ((A, B), (B, C), (C, A)):
				hit &= np.einsum("ij,ij->i", np.cross(e - s, h - s), N) >= 0
			deep[i] = t[hit].max() if hit.any() else 0
		if (deep > 0).any():
			found.append((legend["text"] or tuple(at.round().astype(int).tolist()), float((deep > 0).mean()), float(deep.max())))
	return found


def crossed(tris, eye, places, near=3.0):
	# Which lines from the eye to places close together meet a face more than `near` short of them
	middle, target = tris.mean(1), places.mean(0)
	way = target - eye
	far = np.linalg.norm(way)
	s = np.clip((middle - eye) @ way / far, 0, far)
	wide = np.linalg.norm(tris - middle[:, None], axis=2).max(1) + np.linalg.norm(places - target, axis=1).max()
	a, b, c = np.moveaxis(tris[np.linalg.norm(eye + s[:, None] * way / far - middle, axis=1) <= wide], 1, 0)
	b, c, p, met = b - a, c - a, eye - a, np.zeros(len(places), bool)
	r = np.cross(p, b)
	for i, place in enumerate(places):
		far = np.linalg.norm(place - eye)
		way = (place - eye) / far
		h = np.cross(way, c)
		e = (b * h).sum(1)
		e = np.where(np.abs(e) > 1e-9, e, np.inf)
		u, v, t = (p * h).sum(1) / e, r @ way / e, (c * r).sum(1) / e
		met[i] = ((u >= 0) & (v >= 0) & (u + v <= 1) & (t > 40) & (t < far - near)).any()
	return met


def dim(m):
	# Each lamp's share seen from the eye at rest and from the best lean, a cover over it closed for the first and raised for the
	# second, and whether a line from any lean to the middle of what a closed cover holds, which is what a click follows, passes the cover
	tris = {}
	for node, part in m.parts.items():
		if node != "pane":
			v = np.asarray(part.vertices, float)
			tris[node] = np.array([v[[f[0], f[k], f[k + 1]]] for f, finish in zip(part.faces, part.finishes) if finish != "glass" for k in range(1, len(f) - 1)]).reshape(-1, 3, 3)
	shut, found = np.concatenate(list(tris.values())), {}
	eyes, k = np.array(shell.EYE) + np.array(HEADS, float), np.linspace(-0.96, 0.96, 7)
	for name, lamp in sorted(m.lamps.items()):
		at, right, up = (np.asarray(lamp[w], float) for w in ("at", "right", "up"))
		places = np.array([at + right * a * lamp["size"][0] / 2 + up * b * lamp["size"][1] / 2 for a in k for b in k])
		cover, open_, passed = f"{name}_guard", shut, False
		if cover in tris:
			j = m.joints[cover]
			n, angle = np.asarray(j["axis"], float) / np.linalg.norm(j["axis"]), j["keys"][-1][1]
			d = tris[cover] - j["at"]
			raised = d * np.cos(angle) + np.cross(n, d) * np.sin(angle) + (d @ n)[..., None] * n * (1 - np.cos(angle)) + j["at"]
			open_ = np.concatenate([raised, *(t for node, t in tris.items() if node != cover)])
			passed = any(not crossed(tris[cover], eye, np.asarray(m.grips[name][0], float)[None]).any() for eye in eyes)
		found[name] = (1 - crossed(shut, eyes[0], places).mean(), max(1 - crossed(open_, eye, places).mean() for eye in eyes), passed)
	return found


if __name__ == "__main__":
	m = build.model()
	where, paint = look.triangles(m, ("pane",))
	folder = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else None
	share_, shares = map(int, sys.argv[sys.argv.index("--part") + 1].split("/")) if "--part" in sys.argv else (1, 1)
	total, places = 0, []
	for name, share, deep, under in buried(m) if share_ == 1 else ():
		print(f"{name}: {share:.0%} of its face lies under the lining, by up to {deep:.1f} mm, and {under or 'nothing on it'}", flush=True)
		total += 1
	for words, share, deep in covered(m) if share_ == 1 else ():
		print(f"legend {words}: {share:.0%} of it lies under something, by up to {deep:.1f} mm", flush=True)
		total += 1
	for name, (rest, best, passed) in dim(m).items() if share_ == 1 else ():
		if rest < RESTING or best < LEANT or passed:
			print(f"lamp {name}: {rest:.0%} seen from the eye at rest, {best:.0%} from the best lean{', and a click passes its closed cover' if passed else ''}", flush=True)
			total += 1
	for h, head in list(enumerate(HEADS if "--one" not in sys.argv else HEADS[:1]))[share_ - 1::shares]:
		eye = np.array(shell.EYE) + head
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
	row = slits = 0
	for target, a, e in (OUTSIDE if "--one" not in sys.argv else OUTSIDE[:1])[share_ - 1::shares]:
		a, e = np.radians([a, e])
		at = np.array(target) + 6000 * np.array([-np.cos(a) * np.cos(e), np.sin(a) * np.cos(e), np.sin(e)])
		picture, bad = through(where, paint, at, target)
		slits += len(bad) if len(bad) <= SLIT else 0
		if len(bad) > SLIT:
			row += len(bad)
			places.append(bad)
	print(f"from outside, through the glass: {row} leaking lines, and {slits} through slits", flush=True)
	total += row
	p = np.concatenate(places)
	if len(p):      # where they leave, in boxes of 200 by 100 by 100 mm
		box, count = np.unique((np.round(p / [200, 100, 100]) * [200, 100, 100]).astype(int), axis=0, return_counts=True)
		for i in np.argsort(-count)[:14]:
			print("   at", box[i].tolist(), count[i])
	print("closed" if not total else f"NOT CLOSED: {total}")
	sys.exit(bool(total))
