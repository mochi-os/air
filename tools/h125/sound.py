#!/usr/bin/env python3
# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Measure what a real AS350 sounds like, for the game's own (web/src/game/rotorcraft.ts).

Reads the sound of a recording kept in references/ and prints, for each stretch of it, how loud it is in each
octave beside the whole, the steady tones that stand out of it, how those stand to the main rotor's turn, and how
hard each blade beats the rest. The recording gives measurements alone: nothing of it goes into the game. Its
microphone hears little below 60 Hz and its level sets itself, so only shares and pitches are read. Needs ffmpeg.

The start is read by its own two lines, the compressor's shaft and its blades, which rise together.

Usage: sound.py [RECORDING.wav [FROM TO]]   (a sound of our own, to compare)
"""
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
RECORDING = HERE / "references/sound/cbp-as350-320931.mp4"
RATE = 48000
OCTAVES = (16, 31, 63, 125, 250, 500, 1000, 2000, 4000, 8000)
# what is heard, from and to, s
STRETCHES = {"outside, hovering": (51.5, 60), "inside, hovering": (117, 128), "inside, cruising": (135, 158.5), "inside, cruising again": (191, 207)}
START = (100.4, 110.6)
TAIL = 5.2383  # the tail rotor's turns to one of the main's (facts.json)


def heard(path):
	raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, check=True).stdout
	return np.frombuffer(raw, "<i2") / 32768


def spectrum(x, n):
	n = min(n, len(x))
	window, half = np.hanning(n), n // 2
	count = (len(x) - n) // half + 1
	power = sum(np.abs(np.fft.rfft(x[i * half:i * half + n] * window)) ** 2 for i in range(count)) / count
	return np.fft.rfftfreq(n, 1 / RATE), power * 2 / (RATE * np.sum(window ** 2))


def octaves(x):
	# each octave's share of the whole, dB
	f, p = spectrum(x, 4096)
	return [10 * np.log10(p[(f >= c / 2 ** 0.5) & (f < c * 2 ** 0.5)].sum() * f[1] / np.mean(x ** 2) + 1e-12) for c in OCTAVES]


def line(x, near, within, n=65536):
	# the strongest pitch within so many Hz of one
	f, p = spectrum(x, n)
	q = (f > near - within) & (f < near + within)
	i = np.argmax(p * q)
	a, b, c = np.log(p[i - 1:i + 2] + 1e-30)
	return f[i] + 0.5 * (a - c) / (a - 2 * b + c) * f[1]


def tones(x, least=9, most=14):
	# the pitches that stand so many dB over what lies round them, with each one's share of the whole, dB
	f, p = spectrum(x, 65536)
	d, out = 10 * np.log10(p + 1e-14), []
	for i in range(3, np.searchsorted(f, 11000)):
		if f[i] < 8 or d[i] < d[i - 3:i + 4].max():
			continue
		reach = max(20, int(0.03 * i))
		if d[i] - np.median(d[max(0, i - reach):i + reach]) > least:
			out.append((f[i], 10 * np.log10(p[i - 2:i + 3].sum() * f[1] / np.mean(x ** 2))))
	return sorted(sorted(out, key=lambda t: -t[1])[:most])


def beat(x, passing):
	# how much the rush from 300 to 6,000 Hz rises and falls at a rate and its next two, a share of its mean
	s = np.fft.rfft(x)
	f = np.fft.rfftfreq(len(x), 1 / RATE)
	s[(f < 300) | (f > 6000)] = 0
	e = np.fft.irfft(s, len(x)) ** 2
	step = RATE // 400
	e = e[:len(e) // step * step].reshape(-1, step).mean(1)
	g = np.abs(np.fft.rfft((e - e.mean()) * np.hanning(len(e)))) * 4 / len(e) / e.mean()
	f = np.fft.rfftfreq(len(e), 1 / 400)
	return [g[(f > k * passing - 0.8) & (f < k * passing + 0.8)].max() for k in (1, 2, 3)]


def told(name, x):
	print(f"{name}: " + ", ".join(f"{c} Hz {v:.1f}" for c, v in zip(OCTAVES, octaves(x))) + " dB")
	turn = line(x, 138.8, 6) / 2 / 2 / TAIL  # by the tail rotor's second tone, which every stretch has
	print(f"  the main rotor at {60 * turn:.0f} rpm; its blades beat the rush by {', '.join(f'{v:.2f}' for v in beat(x, 3 * turn))}")
	print("  tones, Hz (dB, times the main rotor's turn): " + ", ".join(f"{f:.0f} ({v:.0f}, {f / turn:.1f})" for f, v in tones(x)))


if __name__ == "__main__":
	if len(sys.argv) > 1:
		x = heard(sys.argv[1])
		told(sys.argv[1], x[int(float(sys.argv[2]) * RATE):int(float(sys.argv[3]) * RATE)] if len(sys.argv) > 3 else x)
		sys.exit()
	x = heard(RECORDING)
	for name, (a, b) in STRETCHES.items():
		told(name, x[int(a * RATE):int(b * RATE)])
	print("starting: s, the compressor's shaft, Hz and as a share of its rated 868.5, and its next line over it")
	for i in range(int(START[1] - START[0])):
		at = START[0] + i
		s = x[int(at * RATE):int((at + 1) * RATE)]
		low, high = line(s, 155 + 7.5 * i, 14, 32768), line(s, 5450 + 290 * i, 260, 16384)
		print(f"  {at + 0.5:.1f}: {low:.0f} ({100 * low / 868.5:.0f}%), {high / low:.1f}")
