#!/usr/bin/env python3
# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Write the Chinese characters the cockpits use as outlines: web/src/assets/chinese.json, which the
panels' legends are laid from and the displays write with (web/src/game/chinese.ts).

The face is Noto Sans CJK SC Bold (Adobe and Google, SIL Open Font License 1.1), read through cairo. Only
the characters found in SOURCES are taken, so a word added there needs this run again; chinese.test.ts
fails where one is missing.

Usage: chinese.py [--check]   (--check writes nothing and fails where the file would change)

Units: thousandths of the character's square, x from its left edge, y up from its foot. Each character is
its closed outlines, x and y in turn, curves cut into lines that leave them by no more than TOLERANCE.
"""
import json, sys
from pathlib import Path

import cairo

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web/src/assets/chinese.json"
SOURCES = ("tools/j20/interior.json", "tools/j20/*.py", "tools/j35/interior.json", "tools/j35/*.py", "tools/j15t/interior.json", "tools/j15t/*.py", "web/src/game/j20*.ts", "web/src/game/j35*.ts", "web/src/game/j15t*.ts")
FAMILY, SIZE, TOLERANCE = "Noto Sans CJK SC", 1000, 2.5


def characters():
	found = set()
	for pattern in SOURCES:
		for path in ROOT.glob(pattern):
			if ".test." not in path.name:
				found |= {c for c in path.read_text(encoding="utf-8") if "\u4e00" <= c <= "\u9fff"}
	return sorted(found)


def outlines(context, character):
	context.new_path()
	context.move_to(0, 0)
	context.text_path(character)
	rings, ring = [], []
	for kind, points in context.copy_path_flat():
		if kind == cairo.PATH_MOVE_TO:
			ring = [points]
		elif kind == cairo.PATH_LINE_TO:
			ring.append(points)
		elif len(ring) > 2:
			rings.append(ring)
			ring = []
	whole = []
	for ring in rings:
		flat = []
		for x, y in ring:
			p = (round(x), round(-y) + 120)      # the square's foot lies 0.12 under the baseline
			if not flat or p != flat[-1]:
				flat.append(p)
		if flat[0] == flat[-1]:
			flat.pop()
		if len(flat) > 2:
			whole.append([v for p in flat for v in p])
	return whole


def build():
	context = cairo.Context(cairo.ImageSurface(cairo.FORMAT_A8, 8, 8))
	context.select_font_face(FAMILY, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
	context.set_font_size(SIZE)
	context.set_tolerance(TOLERANCE)
	options = cairo.FontOptions()
	options.set_hint_style(cairo.HINT_STYLE_NONE)
	options.set_hint_metrics(cairo.HINT_METRICS_OFF)
	context.set_font_options(options)
	glyphs = {}
	for c in characters():
		if round(context.text_extents(c).x_advance) != SIZE:
			raise RuntimeError(f"{c} is not a full square: is {FAMILY} installed?")
		glyphs[c] = outlines(context, c)
		if not glyphs[c]:
			raise RuntimeError(f"{c} has no outline")
	return json.dumps(glyphs, ensure_ascii=False, separators=(",", ":")).replace('],"', '],\n"') + "\n"


if __name__ == "__main__":
	text = build()
	if "--check" in sys.argv:
		same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
		print("as written" if same else "chinese.json would change: run tools/chinese.py")
		sys.exit(not same)
	OUT.write_text(text, encoding="utf-8")
	print(f"{len(json.loads(text))} characters, {len(text.encode()) / 1000:.0f} kB")
