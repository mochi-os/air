# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The cockpit's lettering as strokes, in letters' heights: the exterior's stencil capitals (../letters.py) with what the
# panels need beyond them, drawn after inside-cockpit-georgen-509-cockpit's engraving. The game's own face has no Cyrillic,
# so every legend goes to it as strokes.
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("su57_letters", Path(__file__).resolve().parent.parent / "letters.py")
letters = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(letters)
O, LOW = letters.O, letters.LOW
STROKES = letters.STROKES | {
	"Ё": letters.STROKES["Е"] + [[(0.14, 1.16), (0.16, 1.16)], [(0.4, 1.16), (0.42, 1.16)]],
	"Ц": [[(0, 1), (0, 0), (0.64, 0), (0.64, -0.2)], [(0.54, 1), (0.54, 0)]],
	"Щ": [[(0, 1), (0, 0), (0.86, 0), (0.86, -0.2)], [(0.38, 0), (0.38, 1)], [(0.76, 0), (0.76, 1)]],
	"Ъ": [[(0, 1), (0.16, 1), (0.16, 0), (0.54, 0), (0.68, 0.13), (0.68, 0.42), (0.54, 0.55), (0.16, 0.55)]],
	"Э": [[(0, 0.82), (0.14, 1), (0.42, 1), (0.56, 0.84), (0.56, 0.16), (0.42, 0), (0.14, 0), (0, 0.18)], [(0.2, 0.52), (0.56, 0.52)]],
	"0": [O], "3": letters.STROKES["З"],
	"4": [[(0.42, 0), (0.42, 1), (0, 0.3), (0.58, 0.3)]],
	"6": [[(0.52, 0.86), (0.4, 1), (0.14, 1), (0, 0.84), (0, 0.16), (0.14, 0), (0.42, 0), (0.56, 0.15), (0.56, 0.42), (0.42, 0.57), (0.14, 0.57), (0, 0.42)]],
	"9": [[(0.04, 0.14), (0.16, 0), (0.42, 0), (0.56, 0.16), (0.56, 0.84), (0.42, 1), (0.14, 1), (0, 0.85), (0, 0.58), (0.14, 0.43), (0.42, 0.43), (0.56, 0.58)]],
	"+": [[(0.04, 0.48), (0.52, 0.48)], [(0.28, 0.24), (0.28, 0.72)]], "−": [[(0.04, 0.48), (0.52, 0.48)]],
	"/": [[(0, 0), (0.4, 1)]], ",": [[(0.08, 0.06), (0, -0.14)]], ":": [[(0.05, 0.2), (0.05, 0.24)], [(0.05, 0.7), (0.05, 0.74)]],
	"↑": [[(0.25, 0), (0.25, 1)], [(0.02, 0.7), (0.25, 1), (0.48, 0.7)]], "↓": [[(0.25, 0), (0.25, 1)], [(0.02, 0.3), (0.25, 0), (0.48, 0.3)]],
	"►": [[(0, 0.3), (0, 0.7), (0.62, 0.5), (0, 0.3)], [(0.05, 0.38), (0.05, 0.62), (0.42, 0.5), (0.05, 0.38)], [(0.08, 0.5), (0.3, 0.5)]],
	"◄": [[(0.62, 0.3), (0.62, 0.7), (0, 0.5), (0.62, 0.3)], [(0.57, 0.38), (0.57, 0.62), (0.2, 0.5), (0.57, 0.38)], [(0.54, 0.5), (0.32, 0.5)]],
	"☼": [[(0.5, 0.2), (0.5, 0.8)], [(0.2, 0.5), (0.8, 0.5)], [(0.29, 0.29), (0.71, 0.71)], [(0.29, 0.71), (0.71, 0.29)]],
}
SPACE = 0.42


def width(letter):
	points = [x for line in STROKES[letter] for x, _ in line]
	return max(points) if points else SPACE


def long(text):
	return sum(width(c) + letters.GAP for c in text) - letters.GAP


def lines(text):
	# A line's strokes about its middle, in its letters' heights: across from -long/2, up from -0.5
	out, x = [], -long(text) / 2
	for c in text:
		out += [[(x + a, b - 0.5) for a, b in stroke] for stroke in STROKES[c]]
		x += width(c) + letters.GAP
	return out
