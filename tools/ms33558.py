#!/usr/bin/env python3
# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Trace MS33558C's letters and numerals into the single-stroke face the cockpits' legends are drawn in:
web/src/assets/ms33558.json.

Source: MS33558C, Numerals and Letters, Aircraft Instrument Dial, Standard Form of (26 January 1968, notices
to 2021; Distribution Statement A), its one sheet as scanned at 300 ppi (ASSIST, EverySpec), A-Z and 0-9 drawn
in uniform strokes with round ends. MIL-M-18012B 3.1.2.1.1 and 3.1.2.2.1 set the spacing: about one stroke
width between letters and digits, one letter width between words.

Usage: ms33558.py <sheet.png> [<out.json>]   (the sheet: pdfimages -png MS33558C.pdf)

Each glyph is thinned to its skeleton, the skeleton split into strokes at its ends and junctions, each
stroke's free ends carried to where a round cap meets the ink's end, corners the skeleton rounds off put back
where the strokes' lines meet, and every vertex then moved to minimise the area where the strokes, drawn at
one width with round caps and mitred joins (round past the limit), and the ink disagree. The face's units are
the cap height: y up from the baseline, x from the glyph's left ink edge; strokes are centrelines.
"""
import json, math, sys
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
# the sheet's rows: their glyphs left to right, and the band of scan lines each lies in
ROWS = [("ABCDEFG", 540, 735), ("HIJKLMN", 785, 980), ("OPQRSTU", 1035, 1240), ("VWXYZ", 1285, 1470), ("012345", 1615, 1810), ("6789", 1860, 2055)]
COLUMNS = (500, 2000)   # left of the drawing's revision column
LIMIT = 2.0   # the miter limit: square at a right angle, round at an acute one (the sheet's E and L against its A and V)
SS = 4   # supersampling of the fit's drawing
PAD = 8


def components(mask):
	"""The mask's 8-connected components, each an array of (y, x)"""
	label = np.zeros(mask.shape, np.int32); out = []
	for y, x in zip(*np.nonzero(mask)):
		if label[y, x]: continue
		k = len(out) + 1; queue = deque([(y, x)]); label[y, x] = k; points = []
		while queue:
			cy, cx = queue.popleft(); points.append((cy, cx))
			for dy in (-1, 0, 1):
				for dx in (-1, 0, 1):
					yy, xx = cy + dy, cx + dx
					if 0 <= yy < mask.shape[0] and 0 <= xx < mask.shape[1] and mask[yy, xx] and not label[yy, xx]:
						label[yy, xx] = k; queue.append((yy, xx))
		out.append(np.array(points))
	return out


def clean(mask):
	"""Pinholes filled, then the scan's ragged edge smoothed by a 5x5 majority, twice"""
	mask = mask.copy()
	for c in components(~mask):
		edge = c[:, 0].min() == 0 or c[:, 1].min() == 0 or c[:, 0].max() == mask.shape[0] - 1 or c[:, 1].max() == mask.shape[1] - 1
		if not edge and len(c) < 400:
			mask[c[:, 0], c[:, 1]] = True
	for _ in range(2):
		P = np.pad(mask.astype(int), 2)
		total = sum(P[2 + dy:P.shape[0] - 2 + dy, 2 + dx:P.shape[1] - 2 + dx] for dy in range(-2, 3) for dx in range(-2, 3))
		mask = total >= 13
	return mask


def thin(mask):
	"""Zhang-Suen thinning"""
	img = mask.astype(np.uint8)
	while True:
		changed = False
		for step in (0, 1):
			P = np.pad(img, 1)
			p2, p3, p4, p5 = P[:-2, 1:-1], P[:-2, 2:], P[1:-1, 2:], P[2:, 2:]
			p6, p7, p8, p9 = P[2:, 1:-1], P[2:, :-2], P[1:-1, :-2], P[:-2, :-2]
			ring = [p2, p3, p4, p5, p6, p7, p8, p9]
			B = sum(n.astype(int) for n in ring)
			A = sum(((ring[i] == 0) & (ring[(i + 1) % 8] == 1)).astype(int) for i in range(8))
			c = ((p2 * p4 * p6 == 0) & (p4 * p6 * p8 == 0)) if step == 0 else ((p2 * p4 * p8 == 0) & (p2 * p6 * p8 == 0))
			gone = (img == 1) & (B >= 2) & (B <= 6) & (A == 1) & c
			if gone.any():
				img[gone] = 0; changed = True
		if not changed:
			return img


def minimal(skeleton):
	"""Every pixel whose neighbours stay connected without it dropped (the staircase corners thinning leaves)"""
	skeleton = skeleton.copy()
	ring = [(-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1)]
	changed = True
	while changed:
		changed = False
		for y, x in zip(*np.nonzero(skeleton)):
			on = [(dy, dx) for dy, dx in ring if 0 <= y + dy < skeleton.shape[0] and 0 <= x + dx < skeleton.shape[1] and skeleton[y + dy, x + dx]]
			if len(on) < 2: continue
			seen = {on[0]}; stack = [on[0]]
			while stack:
				a = stack.pop()
				for b in on:
					if b not in seen and max(abs(a[0] - b[0]), abs(a[1] - b[1])) == 1:
						seen.add(b); stack.append(b)
			if len(seen) == len(on):
				skeleton[y, x] = 0; changed = True
	return skeleton


def graph(skeleton):
	"""The skeleton's paths between its ends and junctions (as (y, x) pixels), and each pixel's neighbour count"""
	points = set(zip(*np.nonzero(skeleton)))
	def near(p):
		return [(p[0] + dy, p[1] + dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy or dx) and (p[0] + dy, p[1] + dx) in points]
	degree = {p: len(near(p)) for p in points}
	nodes = sorted(p for p in points if degree[p] != 2)
	paths, used = [], set()
	for n in nodes:
		for m in near(n):
			if m in degree and degree[m] != 2 or m in used: continue
			path = [n, m]; used.add(m); previous, current = n, m
			while True:
				ends = [q for q in near(current) if degree[q] != 2 and q != previous and q != n]
				if ends:
					path.append(ends[0]); break
				onward = [q for q in near(current) if q != previous and q not in used and q not in path]
				if not onward: break
				previous, current = current, onward[0]; used.add(current); path.append(current)
			paths.append(path)
	rest = sorted(points - used - set(nodes))
	while rest:
		start = rest[0]; path = [start]; current = start; previous = None
		while True:
			onward = [q for q in near(current) if q != previous and q in rest and q not in path]
			if not onward: break
			previous, current = current, onward[0]; path.append(current)
		path.append(start)
		rest = [q for q in rest if q not in set(path)]
		paths.append(path)
	return paths, degree


def skeleton(mask, height):
	"""The mask's skeleton, its spurs under 0.7 of an eighth of the cap height pruned"""
	sk = minimal(thin(mask))
	short = 0.7 * 0.125 * height
	for _ in range(4):
		paths, degree = graph(sk)
		spurs = [p for p in paths if (degree[p[0]] == 1) != (degree[p[-1]] == 1) and len(p) < short]
		if not spurs: break
		for p in spurs:
			for q in (p[:-1] if degree[p[-1]] != 1 else p[1:]):
				sk[q] = 0
		sk = minimal(thin(sk))
	return graph(sk)[0]


def distance(mask):
	"""Chamfer (3, 4) distance from each pixel of the mask to the nearest pixel outside it, in pixels"""
	d = np.where(mask, 10 ** 6, 0).astype(np.int64)
	h, w = d.shape
	for y in range(h):
		for x in range(w):
			if d[y, x]:
				best = d[y, x]
				if x > 0: best = min(best, d[y, x - 1] + 3)
				if y > 0:
					best = min(best, d[y - 1, x] + 3)
					if x > 0: best = min(best, d[y - 1, x - 1] + 4)
					if x < w - 1: best = min(best, d[y - 1, x + 1] + 4)
				d[y, x] = best
	for y in range(h - 1, -1, -1):
		for x in range(w - 1, -1, -1):
			if d[y, x]:
				best = d[y, x]
				if x < w - 1: best = min(best, d[y, x + 1] + 3)
				if y < h - 1:
					best = min(best, d[y + 1, x] + 3)
					if x < w - 1: best = min(best, d[y + 1, x + 1] + 4)
					if x > 0: best = min(best, d[y + 1, x - 1] + 4)
				d[y, x] = best
	return d / 3.0


def simplify(points, tolerance):
	"""Douglas-Peucker"""
	points = np.asarray(points, float)
	if len(points) < 3: return points
	a, b = points[0], points[-1]
	ab = b - a; L = np.linalg.norm(ab); d = points - a
	off = np.linalg.norm(d, axis=1) if L < 1e-9 else np.abs(ab[0] * d[:, 1] - ab[1] * d[:, 0]) / L
	i = int(np.argmax(off))
	if off[i] > tolerance:
		return np.vstack([simplify(points[:i + 1], tolerance)[:-1], simplify(points[i:], tolerance)])
	return np.array([a, b])


def smooth(points, sigma=2.0):
	"""A Gaussian along the path, its window narrowed near the ends so they hold"""
	points = np.asarray(points, float); n = len(points)
	if n < 5: return points
	reach = int(3 * sigma); out = points.copy()
	for i in range(1, n - 1):
		m = min(i, n - 1 - i, reach)
		k = np.exp(-0.5 * (np.arange(-m, m + 1) / sigma) ** 2)
		out[i] = (points[i - m:i + m + 1] * k[:, None]).sum(0) / k.sum()
	return out


def length(p):
	return float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum())


def strokes(paths, mask, half):
	"""The skeleton's paths (x, y) made strokes: free ends carried to the ink's end less a half width, each
	simplified, a junction a stroke's width short of a corner moved to it, and a corner the skeleton rounds
	off put back where its strokes' lines meet"""
	far = distance(mask)
	def inside(q):
		i = np.round(q).astype(int)
		return 0 <= i[1] < mask.shape[0] and 0 <= i[0] < mask.shape[1] and far[i[1], i[0]] >= 0.5 * half
	paths = [np.array(p, float) for p in paths]
	ends = {}
	for k, p in enumerate(paths):
		for e in (0, -1):
			ends.setdefault(tuple(p[e].astype(int)), []).append(k)
	out = []
	for k, raw in enumerate(paths):
		p = smooth(raw)
		closed = np.linalg.norm(raw[0] - raw[-1]) < 2
		for e in (0, -1):
			key = tuple(raw[e].astype(int))
			shared = len(ends[key]) > 1 or any(q != key and max(abs(key[0] - q[0]), abs(key[1] - q[1])) <= 2 for q in ends)
			if shared or closed or len(p) < 4: continue
			tip = p[e]; back = p[-9] if e == -1 else p[min(8, len(p) - 1)]
			u = tip - back; u /= max(np.linalg.norm(u), 1e-9)
			t = 0.0
			while True:
				q = np.round(tip + u * (t + half)).astype(int)
				if not (0 <= q[1] < mask.shape[0] and 0 <= q[0] < mask.shape[1]) or not mask[q[1], q[0]]: break
				t += 0.5
			if t > 0:
				p = np.vstack([p, tip + u * t]) if e == -1 else np.vstack([tip + u * t, p])
		out.append(simplify(p, 1.0))
	w = 2 * half
	# a short free stub at a junction of two strokes meeting at an acute angle points to their corner (the
	# skeleton joins a corner a stroke's width short of it): the two strokes are carried to its tip
	changed = True
	while changed:
		changed = False
		for k, p in enumerate(out):
			if length(p) > 1.3 * w: continue
			for e, f in ((0, -1), (-1, 0)):
				node = p[e]
				others = [(j, s) for j, q in enumerate(out) if j != k for s in (0, -1) if np.linalg.norm(q[s] - node) < 3]
				free = not any(np.linalg.norm(q[s] - p[f]) < 3 for j, q in enumerate(out) if j != k for s in (0, -1))
				if len(others) != 2 or not free: continue
				def leaving(j, s):
					q = out[j] if s == 0 else out[j][::-1]
					run = 0
					for a, b in zip(q, q[1:]):
						run += np.linalg.norm(b - a)
						if run >= 2.5 * w: return (b - q[0]) / np.linalg.norm(b - q[0])   # past the junction's bend
					return (q[-1] - q[0]) / np.linalg.norm(q[-1] - q[0])
				(j1, s1), (j2, s2) = others
				if math.degrees(math.acos(np.clip(leaving(j1, s1) @ leaving(j2, s2), -1, 1))) >= 50: continue
				tip = p[f].copy()
				for j, s in others:
					q = out[j] if s == 0 else out[j][::-1]
					keep = [v for v in q if np.linalg.norm(v - node) > w]
					q = np.vstack([tip, keep]) if keep else np.vstack([tip, q[-1]])
					out[j] = q if s == 0 else q[::-1]
				del out[k]; changed = True
				break
			if changed: break
	for k, p in enumerate(out):
		changed = True
		while changed and len(p) >= 4:
			changed = False
			seg = np.linalg.norm(np.diff(p, axis=0), axis=1)
			for i in range(1, len(p) - 1):
				for j in range(i, len(p) - 1):
					if seg[i - 1] < 1.2 * w or seg[j] < 1.2 * w: continue
					if j > i and seg[i:j].sum() > 1.5 * w: break
					a0, a1, b0, b1 = p[i - 1], p[i], p[j], p[j + 1]
					u, v = a1 - a0, b1 - b0
					turn = math.degrees(math.acos(np.clip(u @ v / (np.linalg.norm(u) * np.linalg.norm(v)), -1, 1)))
					if turn < 30: continue
					M = np.array([u, -v]).T
					if abs(np.linalg.det(M)) < 1e-9: continue
					X = a0 + u * np.linalg.solve(M, b0 - a0)[0]
					if np.linalg.norm(X - (a1 + b0) / 2) > 1.5 * w or not inside(X): continue
					if j == i and np.linalg.norm(X - a1) < 0.5: continue
					p = np.vstack([p[:i], X, p[j + 1:]]); changed = True
					break
				if changed: break
		out[k] = p
	return out


def draw(strokes, half, shape, limit=LIMIT, scale=SS):
	"""The strokes drawn at the half width (round caps, mitred joins, round past the limit): each pixel's
	coverage in [0, 1]"""
	im = Image.new("L", (shape[1] * scale, shape[0] * scale), 0); d = ImageDraw.Draw(im); h = half * scale
	def disk(v): d.ellipse([v[0] - h, v[1] - h, v[0] + h, v[1] + h], fill=255)
	for p in strokes:
		p = np.asarray(p, float) * scale + (scale - 1) / 2
		closed = len(p) > 2 and np.linalg.norm(p[0] - p[-1]) < 1e-6
		for a, b in zip(p, p[1:]):
			u = b - a; L = np.linalg.norm(u)
			if L < 1e-9: continue
			n = np.array([-u[1], u[0]]) / L * h
			d.polygon([tuple(a + n), tuple(b + n), tuple(b - n), tuple(a - n)], fill=255)
		for i in list(range(1, len(p) - 1)) + ([0] if closed else []):
			v = p[i]; a = p[i - 1] if i > 0 else p[-2]; b = p[i + 1]
			u1, u2 = v - a, b - v
			l1, l2 = np.linalg.norm(u1), np.linalg.norm(u2)
			if l1 < 1e-9 or l2 < 1e-9: disk(v); continue
			u1, u2 = u1 / l1, u2 / l2
			theta = math.acos(float(np.clip(-u1 @ u2, -1, 1)))   # the angle between the strokes at v
			if theta < 1e-3 or 1 / math.sin(theta / 2) > limit:
				disk(v); continue
			side = 1 if (u1[0] * u2[1] - u1[1] * u2[0]) < 0 else -1   # the turn's outer side
			n1 = np.array([-u1[1], u1[0]]) * h * side; n2 = np.array([-u2[1], u2[0]]) * h * side
			bisector = n1 + n2; bisector /= max(np.linalg.norm(bisector), 1e-9)
			d.polygon([tuple(v), tuple(v + n1), tuple(v + bisector * h / math.sin(theta / 2)), tuple(v + n2)], fill=255)
		if not closed:
			disk(p[0]); disk(p[-1])
	return np.asarray(im, float).reshape(shape[0], scale, shape[1], scale).mean(axis=(1, 3)) / 255


def cost(strokes, half, mask):
	return float(np.abs(draw(strokes, half, mask.shape) - mask).sum())


def fit(strokes, half, mask, steps=(2, 1, 0.5, 0.25), passes=4):
	"""Each vertex moved in turn while the drawing's disagreement with the ink falls"""
	strokes = [np.array(p, float) for p in strokes]
	best = cost(strokes, half, mask)
	for step in steps:
		for _ in range(passes):
			improved = False
			for p in strokes:
				closed = len(p) > 2 and np.linalg.norm(p[0] - p[-1]) < 1e-6
				for i in range(len(p) - (1 if closed else 0)):
					for move in ((step, 0), (-step, 0), (0, step), (0, -step)):
						old = p[i].copy(); p[i] = old + move
						if closed and i == 0: p[-1] = p[0]
						c = cost(strokes, half, mask)
						if c < best - 1e-6:
							best = c; improved = True
						else:
							p[i] = old
							if closed and i == 0: p[-1] = p[0]
			if not improved: break
	return strokes, best


def prune(strokes, half, mask, best):
	"""A short stroke goes, shortest first, if the ink does not need it (within 1% of the disagreement)"""
	kept = set()
	def key(p): return tuple(np.round(p, 1).ravel())
	while True:
		short = [k for k in range(len(strokes)) if length(strokes[k]) <= 2.6 * half and key(strokes[k]) not in kept]
		if not short or len(strokes) == 1:
			return strokes, best
		k = min(short, key=lambda k: length(strokes[k]))
		trial, c = fit(strokes[:k] + strokes[k + 1:], half, mask, steps=(1, 0.5), passes=2)
		if c <= best * 1.01:
			strokes, best = trial, c
		else:
			kept.add(key(strokes[k]))
	return strokes, best


def glyphs(sheet):
	"""Each glyph of the sheet: its ink (cleaned, padded), where that lies on the sheet, and its row"""
	ink = np.array(Image.open(sheet).convert("L")) < 128
	out = {}
	for row, (letters, y0, y1) in enumerate(ROWS):
		band = ink[y0:y1, COLUMNS[0]:COLUMNS[1]]
		found = sorted((c for c in components(band) if len(c) > 2000), key=lambda c: c[:, 1].min())
		if len(found) != len(letters):
			raise ValueError(f"row {letters}: {len(found)} glyphs found")
		for ch, c in zip(letters, found):
			c = c + [y0, COLUMNS[0]]
			mask = np.zeros(ink.shape, bool); mask[c[:, 0], c[:, 1]] = True
			ya, xa, yb, xb = int(c[:, 0].min()), int(c[:, 1].min()), int(c[:, 0].max()), int(c[:, 1].max())
			out[ch] = {"row": row, "box": (xa, ya, xb, yb), "mask": clean(mask[ya - PAD:yb + PAD + 1, xa - PAD:xb + PAD + 1])}
	return out


def trace(mask, height):
	"""A glyph's strokes, in its padded mask's pixels (x, y), at the stroke's half width measured off it"""
	paths = [[(x, y) for y, x in p] for p in skeleton(mask, height)]
	far = distance(mask)
	pixels = np.array([q for p in paths for q in p])
	half = float(np.median(far[pixels[:, 1], pixels[:, 0]]))
	return strokes(paths, mask, half), half


def designed(stroke):
	"""The characters the cockpits' legends use that MS33558C does not draw, in its manner: '-' at the E's bar
	height and about half a letter wide, '/' across the cap height, and arrows (a stem and a mitred head)"""
	s = stroke / 2
	return {
		"-": [[[s, 0.5], [0.42 - s, 0.5]]],
		"/": [[[s, s], [0.5 - s, 1 - s]]],
		"↑": [[[0.3, s], [0.3, 1 - s]], [[s, 0.7 - s], [0.3, 1 - s], [0.6 - s, 0.7 - s]]],
		"↓": [[[0.3, 1 - s], [0.3, s]], [[s, 0.3 + s], [0.3, s], [0.6 - s, 0.3 + s]]],
	}


def face(sheet):
	found = glyphs(sheet)
	traced = {}
	for ch, g in found.items():
		xa, ya, xb, yb = g["box"]
		traced[ch] = trace(g["mask"], yb - ya + 1)
		print(ch, "traced", flush=True)
	half = float(np.median([h for _, h in traced.values()]))   # one width for the face: the glyphs' median
	result = {}
	rows = {}
	for ch, g in found.items():
		rows.setdefault(g["row"], []).append(g["box"])
	baseline = {r: float(np.median([b[3] for b in boxes])) + 0.5 for r, boxes in rows.items()}   # ink bottoms
	top = {r: float(np.median([b[1] for b in boxes])) - 0.5 for r, boxes in rows.items()}
	for ch, g in found.items():
		mask = g["mask"].astype(float)
		lines, own = traced[ch]
		# the shape fitted at the glyph's own weight (the sheet prints some bolder than others), then
		# refitted at the face's one weight
		lines, best = fit(lines, own, mask)
		lines, best = prune(lines, own, mask, best)
		cover = draw(lines, own, mask.shape)
		area = mask.sum()
		shape = {"missed": round(float(np.clip(mask - cover, 0, 1).sum() / area), 4), "spilled": round(float(np.clip(cover - mask, 0, 1).sum() / area), 4)}
		lines, best = fit(lines, half, mask, steps=(1, 0.5, 0.25), passes=3)
		lines = [simplify(p, 0.6) if np.linalg.norm(p[0] - p[-1]) > 1e-6 else np.vstack([simplify(p[:-1], 0.6), p[:1]]) for p in lines]   # the fit's sub-pixel kinks in a straight stroke dropped
		cover = draw(lines, half, mask.shape)
		xa, ya, xb, yb = g["box"]; r = g["row"]
		H = baseline[r] - top[r]
		def unit(v): return [round((v[0] + xa - PAD - (xa - 0.5)) / H, 4), round((baseline[r] - (v[1] + ya - PAD)) / H, 4)]
		result[ch] = {"advance": None, "width": round((xb - xa + 1) / H, 4), "strokes": [[unit(v) for v in p] for p in lines],
			"fit": {"shape": shape, "weight": round(own / half, 3),
				"missed": round(float(np.clip(mask - cover, 0, 1).sum() / area), 4), "spilled": round(float(np.clip(cover - mask, 0, 1).sum() / area), 4)}}
		print(ch, result[ch]["fit"], flush=True)
	heights = [baseline[r] - top[r] for r in rows]
	stroke = round(2 * half / float(np.median(heights)), 4)
	for ch, lines in designed(stroke).items():
		xs = [v[0] for p in lines for v in p]
		result[ch] = {"width": round(max(xs) + stroke / 2, 4), "strokes": lines, "designed": True}
	for g in result.values():
		g["advance"] = round(g["width"] + stroke, 4)
	letters = [result[c]["width"] for c in "ABCDEFGHJKLNOPQRSTUVXYZ"]
	result[" "] = {"width": 0, "advance": round(float(np.median(letters)), 4), "strokes": []}
	return {
		"name": "MS33558C",
		"source": "MS33558C sheet 1 (26 January 1968; Distribution Statement A), scanned at 300 ppi; traced by tools/ms33558.py",
		"units": "the cap height: y up from the baseline, x from the glyph's left ink edge; strokes are centrelines",
		"stroke": stroke,
		"cap": "round",
		"join": {"miter": LIMIT, "beyond": "round"},
		"spacing": "MIL-M-18012B 3.1.2.1.1 and 3.1.2.2.1: one stroke width between characters (in each advance), one letter width between words (the space's advance)",
		"designed": "'-', '/', and the arrows are not on the sheet; drawn in its manner, guessed (standing permission, 2026-12-07)",
		"fit": "each traced glyph against its ink: shape, the fractions of the ink missed and of the drawing spilled at the glyph's own stroke width; weight, that width against the face's; missed and spilled at the face's width",
		"glyphs": dict(sorted(result.items())),
	}


def main():
	if len(sys.argv) not in (2, 3):
		sys.exit(__doc__)
	out = Path(sys.argv[2]) if len(sys.argv) == 3 else ROOT / "web/src/assets/ms33558.json"
	font = face(sys.argv[1])
	out.write_text(json.dumps(font, ensure_ascii=False, separators=(",", ":")) + "\n")
	print("wrote", out)


if __name__ == "__main__":
	main()
