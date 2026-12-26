#!/usr/bin/env python3
# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Write the Chinese characters of the J-15T's head-up display as single strokes, web/src/assets/j15t-strokes.json: a
display that draws with lines shows an outline as two lines a pixel apart, which run together.

The face is Noto Sans CJK SC (Adobe and Google, SIL Open Font License 1.1), as in ../chinese.py. Each character is
thinned to the middle of its strokes, and those followed from end to end.

Usage: strokes.py [--check]   (--check writes nothing and fails where the file would change)

Units: thousandths of the character's square, x from its left edge, y up from its foot, x and y in turn.
"""
import json
import sys
from pathlib import Path

import cairo
import numpy as np

ROOT = Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "web/src/assets/j15t-strokes.json"
SOURCES = ("web/src/game/j15t-hud.ts", "web/src/game/j15t-words.ts")
FAMILY = "Noto Sans CJK SC"
SIZE = 250           # pixels of the square a character is thinned on
WIDE = 17            # and of its strokes, about
OFF = 2.5            # how far a line may leave the pixels it follows
ROUND = ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))      # a pixel's neighbours in turn


def characters():
	return sorted({c for path in SOURCES for c in (ROOT / path).read_text(encoding="utf-8") if "\u4e00" <= c <= "\u9fff"})


def inked(character):
	# Which pixels the character covers, rows down from the top, two clear all round
	surface = cairo.ImageSurface(cairo.FORMAT_A8, SIZE + 4, SIZE + 4)
	context = cairo.Context(surface)
	context.select_font_face(FAMILY)
	context.set_font_size(SIZE)
	if round(context.text_extents(character).x_advance) != SIZE:
		raise RuntimeError(f"{character} is not a full square: is {FAMILY} installed?")
	context.move_to(2, 2 + 0.88 * SIZE)      # the square's foot lies 0.12 under the baseline
	context.show_text(character)
	surface.flush()
	return np.frombuffer(surface.get_data(), np.uint8).reshape(SIZE + 4, -1)[:, : SIZE + 4] > 127


def thin(ink):
	# The middle of the strokes, a pixel wide: edges taken off in turn where that parts nothing (Zhang and Suen)
	ink = ink.copy()
	while True:
		before = ink.sum()
		for turn in (0, 1):
			p = [np.roll(ink, (-y, -x), (0, 1)) for y, x in ROUND]
			many, turns = sum(q.astype(int) for q in p), sum((~a & b).astype(int) for a, b in zip(p, p[1:] + p[:1]))
			north, east, south, west = p[0], p[2], p[4], p[6]
			keeps = (north & east & south) | (east & south & west) if turn == 0 else (north & east & west) | (north & south & west)
			ink &= ~((many >= 2) & (many <= 6) & (turns == 1) & ~keeps)
		if ink.sum() == before:
			return ink


def followed(ink):
	# The lines of a thinned character, from each end or crossing to the next: [[(y, x), ...]], each end a place or a crossing's middle
	on = set(zip(*(v.tolist() for v in np.nonzero(ink))))

	def beside(p):      # a corner is not a neighbour where the way round it is inked
		out = []
		for y, x in ROUND:
			q = (p[0] + y, p[1] + x)
			if q in on and not (y and x and ((p[0] + y, p[1]) in on or (p[0], p[1] + x) in on)):
				out.append(q)
		return out
	near = {p: beside(p) for p in sorted(on)}
	knots = {p for p in near if len(near[p]) != 2}
	middle, left = {}, set(knots)
	while left:      # knots that touch are one
		group, queue = [], [min(left)]
		left.discard(queue[0])
		while queue:
			p = queue.pop()
			group.append(p)
			for q in near[p]:
				if q in left:
					left.discard(q)
					queue.append(q)
		at = tuple(np.mean(group, 0).tolist())
		middle.update({p: at for p in group})
	lines, gone = [], set()

	def walk(p, q):
		line = [middle.get(p, p)]
		while True:
			gone.add((p, q))
			if q in knots:
				gone.add((q, p))
				return [*line, middle[q]]
			line.append(q)
			ahead = [r for r in near[q] if r != p]
			if not ahead or (q, ahead[0]) in gone:
				return line
			p, q = q, ahead[0]
	for p in sorted(knots):
		for q in near[p]:
			if (p, q) not in gone and not (q in knots and middle[p] == middle[q]):
				lines.append(walk(p, q))
	seen = {p for line in lines for p in line} | knots
	for p in near:      # and what closes on itself
		if p not in seen and near[p]:
			line = walk(p, near[p][0])
			seen |= set(line)
			lines.append([*line, line[0]])
	return lines


def length(line):
	return float(np.linalg.norm(np.diff(np.array(line, float), axis=0), axis=1).sum())


def leaner(line, off):
	# A line through fewer of its points, none left out further off than off
	line = np.array(line, float)
	keep, spans = {0, len(line) - 1}, [(0, len(line) - 1)]
	while spans:
		a, b = spans.pop()
		if b - a < 2:
			continue
		way = line[b] - line[a]
		apart = line[a + 1 : b] - line[a]
		size = np.linalg.norm(way)
		far = np.abs(apart[:, 0] * way[1] - apart[:, 1] * way[0]) / size if size > 1e-9 else np.linalg.norm(apart, axis=1)
		k = int(far.argmax())
		if far[k] > off:
			keep.add(a + 1 + k)
			spans += [(a, a + 1 + k), (a + 1 + k, b)]
	return line[sorted(keep)]


def strokes(character):
	ink = inked(character)
	lines = followed(thin(ink))
	while True:      # a short line with a loose end is a corner's, not a stroke's
		ends = [e for line in lines for e in (tuple(line[0]), tuple(line[-1]))]
		short = [line for line in lines if length(line) < 0.8 * WIDE and (ends.count(tuple(line[0])) == 1) != (ends.count(tuple(line[-1])) == 1)]
		if not short:
			break
		lines.remove(min(short, key=length))
		joined = True
		while joined:      # two lines left alone at a crossing go on as one
			joined, ends = False, {}
			for k, line in enumerate(lines):
				ends.setdefault(tuple(line[0]), []).append(k)
				ends.setdefault(tuple(line[-1]), []).append(k)
			for place, (a, *rest) in sorted(ends.items()):
				if len(rest) == 1 and rest[0] != a:
					one, two = lines[a], lines[rest[0]]
					one = one if tuple(one[-1]) == place else one[::-1]
					two = two if tuple(two[0]) == place else two[::-1]
					lines = [line for k, line in enumerate(lines) if k not in (a, rest[0])] + [[*one, *two[1:]]]
					joined = True
					break
	ends = [tuple(e) for line in lines for e in (line[0], line[-1])]
	out = []
	for line in lines:
		loose = [ends.count(tuple(line[k])) == 1 for k in (0, -1)]
		line = leaner(line, OFF)
		for k, other in ((0, 1), (-1, -2)):      # thinning draws a loose end in by half a stroke: out again as far as the ink goes
			if loose[k == -1]:
				way = line[k] - line[other]
				way /= max(np.linalg.norm(way), 1e-9)
				reach = 0
				while reach < WIDE * 0.6 and ink[tuple(np.round(line[k] + way * (reach + 1)).astype(int))]:
					reach += 1
				line[k] += way * max(reach - WIDE * 0.25, 0)
		for a, b in zip(range(len(line) - 1), range(1, len(line))):      # level and upright where they all but are
			for axis in (0, 1):
				if abs(line[a][axis] - line[b][axis]) <= 2 and abs(line[a][1 - axis] - line[b][1 - axis]) > 12 and len(line) == 2:
					line[a][axis] = line[b][axis] = (line[a][axis] + line[b][axis]) / 2
		flat = np.stack([line[:, 1] - 1.5, SIZE + 1.5 - line[:, 0]], 1) * 1000 / SIZE
		out.append(np.round(flat).astype(int).ravel().tolist())
	return sorted(out)


def build():
	made = {c: strokes(c) for c in characters()}
	return json.dumps(made, ensure_ascii=False, separators=(",", ":")).replace(']],"', ']],\n"') + "\n"


if __name__ == "__main__":
	text = build()
	if "--check" in sys.argv:
		same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
		print("as written" if same else f"{OUT.name} would change: run tools/j15t/strokes.py")
		sys.exit(not same)
	OUT.write_text(text, encoding="utf-8")
	print(f"{len(json.loads(text))} characters, {len(text.encode()) / 1000:.0f} kB")
