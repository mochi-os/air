# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# The stores' finishes: each one's colour as a photo shows it (sRGB), its roughness and its metalness. From facts.json.
import forms

FINISHES = {k: v for k, v in forms.FACTS["finishes"].items() if k != "about"}


def linear(c):
	c = c / 255.0
	return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def seen(name):
	return FINISHES[name]["colour"]


COLOURS = {k: tuple(linear(c) for c in v["colour"]) for k, v in FINISHES.items()}
SURFACES = {k: tuple(v["surface"]) for k, v in FINISHES.items()}
