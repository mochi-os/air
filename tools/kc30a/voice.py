#!/usr/bin/env python3
# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Speak the tanker crew's calls (web/src/game/tanker-calls.json) into
web/src/assets/voice/tanker/, one file a phrase, named as refuelling.ts spoken() names it.

Voice: Piper as ../voice.py has it, with the en_US-norman-medium model from rhasspy/piper-voices
(MIT), trained from scratch on LibriVox recordings (public domain), so that the crew do not sound like
the jet's own voice:
  https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/norman/medium/en_US-norman-medium.onnx
  https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/norman/medium/en_US-norman-medium.onnx.json
The headset, the limiter and the packing are ../garmin/voice.py's. This voice runs on for seconds
after a word said alone, so each such word is said three times over and the last is kept.

Usage: voice.py <piper directory> <model.onnx>
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
WEB = HERE.parent.parent / "web/src"
spec = importlib.util.spec_from_file_location("garmin_voice", HERE.parent / "garmin/voice.py")
garmin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(garmin)


def say(lines, piper, model, work):
    """Piper's recordings of (name, text), in work."""
    said = "".join(json.dumps({"text": text, "output_file": f"{work}/{name}.wav"}) + "\n" for name, text in lines)
    subprocess.run(["bwrap", "--ro-bind", "/", "/", "--tmpfs", "/home", "--tmpfs", "/tmp", "--ro-bind", str(piper), str(piper), "--ro-bind", str(model.parent), str(model.parent),
                    "--bind", work, work, "--unshare-net", "--die-with-parent", "--chdir", work, "env", f"LD_LIBRARY_PATH={piper}", str(piper / "piper"), "--model", str(model),
                    "--espeak_data", str(piper / "espeak-ng-data"), "--json-input", "--length_scale", "0.92", "--noise_scale", "0.3", "--noise_w", "0.3"],
                   input=said.encode(), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def last(path):
    """Keep the last of a word's three sayings, what follows the second of its two longest silences; False where
    they do not come apart as three of a length."""
    with wave.open(str(path)) as f:
        rate, form, heard = f.getframerate(), f.getparams(), np.frombuffer(f.readframes(f.getnframes()), np.int16)
    step = rate // 100
    level = np.sqrt(np.add.reduceat((heard / 32768.0) ** 2, np.arange(0, len(heard), step)) / step)
    loud = np.flatnonzero(level > 0.02 * level.max())
    runs = np.split(loud, np.flatnonzero(np.diff(loud) > 1) + 1)
    loud = np.concatenate([r for r in runs if len(r) >= 4])   # a click is no word
    first, second = sorted(np.argsort(-np.diff(loud), kind="stable")[:2])
    says = [loud[first] - loud[0], loud[second] - loud[first + 1], loud[-1] - loud[second + 1]]
    if min(says) < 8 or max(says) > 90 or max(says) > 2.2 * min(says):
        return False
    kept = heard[max(0, (loud[second + 1] - 4) * step):(loud[-1] + 5) * step]
    with wave.open(str(path), "wb") as f:
        f.setparams(form)
        f.writeframes(kept.tobytes())
    return True


def main():
    piper, model = (Path(a).resolve() for a in sys.argv[1:3])
    phrases = json.loads((WEB / "game/tanker-calls.json").read_text())
    out = WEB / "assets/voice/tanker"
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        say([(garmin.recording(p), f"{p}.") for p in phrases if " " in p], piper, model, work)
        alone = [p for p in phrases if " " not in p]
        for _ in range(6):   # it says a word a little differently each time
            say([(garmin.recording(p), f"{p}, {p.lower()}, {p.lower()}.") for p in alone], piper, model, work)
            alone = [p for p in alone if not last(Path(work) / f"{garmin.recording(p)}.wav")]
            if not alone:
                break
        assert not alone, f"never said cleanly: {', '.join(alone)}"
        made = [garmin.shaped(p, work, out) for p in phrases]
    for old in out.glob("*.mp3"):
        if old.stem not in {garmin.recording(p) for p in phrases}:
            print(f"{old.name}: no phrase of ours", file=sys.stderr)
    print(f"{len(made)} phrases, {sum(size for size, _ in made)} bytes")
    print(" ".join(f"{garmin.recording(p)} {long:.2f}" for p, (_, long) in zip(phrases, made)))


if __name__ == "__main__":
    main()
