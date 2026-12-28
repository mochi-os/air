#!/usr/bin/env python3
# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Speak the Garmin units' phrases (web/src/game/garmin/phrases.json) into
web/src/assets/voice/garmin/, one file a phrase, named as voice.ts recording() names it.

The voice, Piper and what they need are ../voice.py's; its headset, limiter and packing too. Each
phrase is spoken once: a sentence is put together from several.

Usage: voice.py <piper directory> <model.onnx> [phrases.json [output directory]]
"""
import json
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEB = HERE.parent.parent / "web/src"
SCALE = 0.92   # Piper's length scale: under 1 is quicker
SAID = {"3d": "three D", "com": "comm", "tel": "tell"}   # words not said as they are written
HEADSET = ["gain", "-8", "highpass", "300", "lowpass", "4800", "equalizer", "2500", "1q", "3",
           "compand", "0.005,0.20", "-60,-60,-30,-14,-20,-9,0,-5", "-12", "-60", "0.01", "norm", "-1"]
LIMIT = ["compand", "0.001,0.06", "-40,-40,-18,-6,0,-1", "-12", "-40", "0.004", "gain", "-l", "13"]
TRIM = ["silence", "1", "0.01", "-50d", "reverse", "silence", "1", "0.01", "-50d", "reverse"]
PAD = ["pad", "0.02", "0.04"]


def recording(phrase):
    return re.sub(r"[^a-z0-9]+", "-", phrase.lower().replace("'", ""))


def aloud(phrase):
    return re.sub(r"\w+", lambda word: SAID.get(word[0].lower(), word[0]), phrase)


def spoken(phrases, piper, model, work):
    """Each phrase's plain recording, by one run of Piper."""
    lines = "".join(json.dumps({"text": f"{aloud(p)}.", "output_file": f"{work}/{recording(p)}.wav"}) + "\n" for p in phrases)
    subprocess.run(["bwrap", "--ro-bind", "/", "/", "--tmpfs", "/home", "--tmpfs", "/tmp", "--ro-bind", str(piper), str(piper), "--ro-bind", str(model.parent), str(model.parent),
                    "--bind", work, work, "--unshare-net", "--die-with-parent", "--chdir", work, "env", f"LD_LIBRARY_PATH={piper}", str(piper / "piper"), "--model", str(model),
                    "--espeak_data", str(piper / "espeak-ng-data"), "--json-input", "--length_scale", str(SCALE)],
                   input=lines.encode(), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def shaped(phrase, work, out):
    """Trimmed, heard through a headset, and packed: its size, and how long it speaks, s."""
    name = recording(phrase)
    raw, trimmed, heard = (Path(work) / f"{name}{end}.wav" for end in ("", "-trimmed", "-headset"))
    subprocess.run(["sox", str(raw), str(trimmed), *TRIM], check=True)
    subprocess.run(["sox", str(trimmed), str(heard), *PAD, *HEADSET, *LIMIT, "rate", "16000", "channels", "1"], check=True)
    target = out / f"{name}.mp3"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(heard), "-c:a", "libmp3lame", "-b:a", "32k", "-map_metadata", "-1", "-id3v2_version", "0", str(target)], check=True)
    return target.stat().st_size, round(float(subprocess.run(["soxi", "-D", str(heard)], check=True, capture_output=True, text=True).stdout), 3)


def main():
    piper, model = (Path(a).resolve() for a in sys.argv[1:3])
    phrases = json.loads(Path(sys.argv[3] if len(sys.argv) > 3 else WEB / "game/garmin/phrases.json").read_text())
    out = Path(sys.argv[4] if len(sys.argv) > 4 else WEB / "assets/voice/garmin")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work, ThreadPoolExecutor(2) as pool:
        spoken(phrases, piper, model, work)
        made = list(pool.map(lambda p: shaped(p, work, out), phrases))
    # what plays them one after another waits each out by this
    (out / "lengths.json").write_text(json.dumps({recording(p): long for p, (_, long) in sorted(zip(phrases, made))}, indent=1) + "\n")
    for old in out.glob("*.mp3"):
        if old.stem not in {recording(p) for p in phrases}:
            print(f"{old.name}: no phrase of ours", file=sys.stderr)
    print(f"{len(made)} phrases, {sum(size for size, _ in made)} bytes")


if __name__ == "__main__":
    main()
