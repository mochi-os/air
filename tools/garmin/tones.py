#!/usr/bin/env python3
# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Write the Perspective Touch+'s tones into web/src/assets/voice/perspective/tones/, one file each.

Garmin's guides name when each sounds and give no pitches, so those are ours: chimes for the crew's
alerts, a falling pair for the autopilot letting go, plain notes for the rest. Needs ffmpeg.

Usage: tones.py [output directory]
"""
import array
import math
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RATE = 16000


def chime(at, pitch, length=0.6):
    return [(at, length, pitch, 0.5), (at, length * 0.7, pitch * 2, 0.16), (at, length * 0.35, pitch * 3.01, 0.08)]


# each note's start, s, length, s, pitch, Hz, and level, 0 to 1
TONES = {
    "warning": chime(0, 988, 0.4) + chime(0.22, 784, 0.5),   # rung again until it is acknowledged
    "caution": chime(0, 784, 0.8),
    "altitude": [(0, 1, 880, 0.4)],
    "message": chime(0, 1047, 0.5),
    "disconnect": [note for k in range(2) for note in ((k * 0.36, 0.2, 1100, 0.5), (k * 0.36 + 0.18, 0.2, 740, 0.5))],
    "stall": [(0, 0.5, 440, 0.34), (0, 0.5, 880, 0.17), (0, 0.5, 1320, 0.1), (0, 0.5, 2200, 0.05)],   # a reed horn, rung again while it lasts
    "click": [(0, 0.018, 2300, 0.4)],
}
STEADY = {"altitude", "disconnect", "stall"}   # held at one loudness, where a chime dies away


def tone(name):
    """Its samples, each note's edges eased against clicks."""
    out = [0.0] * math.ceil(max(at + length for at, length, _, _ in TONES[name]) * RATE)
    for at, length, pitch, level in TONES[name]:
        start = round(at * RATE)
        count = min(round(length * RATE), len(out) - start)
        for i in range(count):
            t = i / RATE
            edge = min(1, t / 0.004, (count - i) / (RATE * 0.006))
            out[start + i] += level * edge * (1 if name in STEADY else math.exp(-3.2 * t / length)) * math.sin(2 * math.pi * pitch * t)
    if max(map(abs, out)) >= 1:
        raise ValueError(f"{name}: past full scale")
    return out


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent.parent / "web/src/assets/voice/perspective/tones"
    out.mkdir(parents=True, exist_ok=True)
    for name in TONES:
        samples = array.array("h", (round(v * 32767) for v in tone(name))).tobytes()
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "-", "-c:a", "libmp3lame", "-b:a", "32k", "-map_metadata", "-1", "-id3v2_version", "0",
                        str(out / f"{name}.mp3")], input=samples, check=True)
    print(f"{len(TONES)} tones")


if __name__ == "__main__":
    main()
