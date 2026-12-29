#!/usr/bin/env python3
# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Write the H125's struck tones into web/src/assets/voice/h125/, one file each: the warning panel's gong and
the Garmin units' chimes.

EASA's evaluation report of 2012 (page 21) says a gong sounds with each red warning, and Garmin's guides when each
chime does. Neither gives a pitch, so these are ours. The horn and the limit's steady tone go on for as long as
their cause does, so the game makes them itself (web/src/game/rotorcraft.ts). Needs ffmpeg.

Usage: tones.py [output directory]
"""
import array
import math
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RATE = 16000

# A struck bar's or bell's partials: pitch over the lowest, level, and how much sooner each dies
BELL = ((1, 1.0, 1.0), (2.0, 0.55, 0.8), (2.76, 0.35, 0.55), (4.07, 0.18, 0.35), (5.4, 0.12, 0.2))
CHIME = ((1, 1.0, 1.0), (2.0, 0.3, 0.7), (3.01, 0.12, 0.4))
# each strike's start, s, length, s, pitch, Hz, level, and what it is struck on
TONES = {
    "gong": [(0, 1.3, 392, 0.42, BELL)],
    "altitude": [(0, 0.5, 932, 0.45, CHIME), (0.25, 0.7, 932, 0.45, CHIME)],
    "message": [(0, 0.6, 1175, 0.4, CHIME)],
    "fail": [(0, 0.35, 440, 0.45, CHIME), (0.22, 0.6, 330, 0.45, CHIME)],
    "click": [(0, 0.016, 2100, 0.35, ((1, 1.0, 1.0),))],
}


def tone(name):
    """Its samples, each strike's edges eased against clicks."""
    out = [0.0] * math.ceil(max(at + length for at, length, *_ in TONES[name]) * RATE)
    for at, length, pitch, level, body in TONES[name]:
        start, whole = round(at * RATE), sum(share for _, share, _ in body)
        count = min(round(length * RATE), len(out) - start)
        for i in range(count):
            t = i / RATE
            edge = min(1, t / 0.003, (count - i) / (RATE * 0.02 if length > 0.1 else RATE * 0.004))
            out[start + i] += level * edge / whole * sum(share * math.exp(-4.5 * t / (length * last)) * math.sin(2 * math.pi * pitch * ratio * t) for ratio, share, last in body if pitch * ratio < RATE / 2)
    if max(map(abs, out)) >= 1:
        raise ValueError(f"{name}: past full scale")
    return out


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent.parent / "web/src/assets/voice/h125"
    out.mkdir(parents=True, exist_ok=True)
    for name in TONES:
        samples = array.array("h", (round(v * 32767) for v in tone(name))).tobytes()
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "-", "-c:a", "libmp3lame", "-b:a", "48k", "-map_metadata", "-1", "-id3v2_version", "0", "-fflags", "+bitexact", str(out / f"{name}.mp3")], input=samples, check=True)
        print(name, (out / f"{name}.mp3").stat().st_size)


if __name__ == "__main__":
    main()
