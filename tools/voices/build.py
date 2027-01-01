#!/usr/bin/env python3
# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Speak the warnings of every jet but the F/A-18C (../voice.py) and the tanker crew's calls, from
web/src/game/voices.json into web/src/assets/voice/<speaker>/<line>.mp3. What each jet says when is in
web/src/game/voices.ts, and where its words come from in claude/plans/air-plan.md, 11.2.

No voice is a known person's. The models, each free to use and share what it says:
  English  Kokoro-82M v1.0 (Apache 2.0)              https://huggingface.co/hexgrad/Kokoro-82M
  Chinese  Kokoro-82M v1.1-zh (Apache 2.0)           https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh
  Russian  Silero v5_cis_base (MIT, LICENSE_CIS)     https://models.silero.ai/models/tts/ru/v5_cis_base.pt

ROOM holds what runs them: packages/ (torch, transformers, pypinyin, numpy and loguru as pip installs them, and the
kokoro and misaki wheels unpacked, for their model and dictionaries) and models/ (kokoro/ and kokoro-zh/, each with
its config.json, its .pth and its voices' .pt files side by side, and silero/). It is downloaded code, so it runs in bubblewrap with no
network and nothing of the home directory. Needs bwrap, sox and ffmpeg, and 3 GB of memory.

Usage: build.py ROOM [--new] [speaker ...]
With --new it makes only those there is no recording of yet.
The recordings are heard as ../voice.py's are: through a headset, limited like a radio, as 16 kHz mono MP3.
"""
import json
import subprocess
import sys
import tempfile
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
WEB = HERE.parent.parent / "web/src"
HEADSET = ["gain", "-8", "highpass", "300", "lowpass", "4800", "equalizer", "2500", "1q", "3",
           "compand", "0.01,0.20", "-60,-60,-30,-14,-20,-9,0,-5", "-3", "norm", "-1"]
LIMIT = ["compand", "0.002,0.06", "-40,-40,-18,-6,0,-1", "0", "-40", "0.004", "norm", "-1"]
TRIM = ["silence", "1", "0.01", "-50d", "reverse", "silence", "1", "0.01", "-50d", "reverse"]
PAD = 0.03   # s of silence either side

# The tanker's figures. A direction is said whole with its feet (refuelling.ts STEPS). What was passed is said whole,
# and cut in two between its thousands and its hundreds, so that any two halves run on as one.
ONES = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
DIRECTIONS = ["forward", "back", "up", "down", "left", "right"]
STEPS = [2, 3, 4, 5, 6, 8, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100]
UNHURRIED = 0.95   # a direction's pace
THOUSANDS = range(1, 32)
UNITS = ["pounds", "kilograms"]
AFAR = 30   # how many miles off the tanker is found (tanker.ts)


def counted(n):
    if n >= 100:
        return f"{ONES[n // 100 - 1]} hundred"
    return ONES[n - 1] if n < 20 else " ".join([TENS[n // 10 - 2], *([ONES[n % 10 - 1]] if n % 10 else [])])


def figures():
    """The tanker's (name, text, the word it is cut at, whether the half before that is kept)."""
    for way in DIRECTIONS:
        yield from ((f"{way}-{feet}", f"{way.capitalize()} {counted(feet)}.", None, None) for feet in STEPS)
    yield from ((f"{n}-thousand", f"{counted(n).capitalize()} thousand two hundred pounds passed.", "two hundred", True) for n in THOUSANDS)
    for unit in UNITS:
        yield (f"{unit}-passed", f"Four thousand {unit} passed.", unit, False)
        yield from ((f"{n}-{unit}-passed", f"Four thousand {counted(n)} {unit} passed.", f"{counted(n)} {unit}", False) for n in range(100, 1000, 100))
    for way in range(10, 361, 10):   # each figure of it by itself, as a pilot says a bearing
        figure = " ".join(["zero", *ONES][int(c)] for c in f"{way:03d}")
        yield (f"bearing-{way:03d}-{AFAR}-miles", f"Bearing {figure} from you, {counted(AFAR)} miles.", None, None)


def spoken(room, jobs, work):
    (work / "jobs.json").write_text(json.dumps(jobs))
    out = work / "said"
    out.mkdir()
    subprocess.run(["bwrap", "--ro-bind", "/usr", "/usr", "--ro-bind", "/etc/ld.so.cache", "/etc/ld.so.cache", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/bin", "/bin",
                    "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--ro-bind", str(room / "packages"), "/room", "--ro-bind", str(room / "models"), "/models",
                    "--ro-bind", str(HERE / "speak.py"), "/speak.py", "--ro-bind", str(work / "jobs.json"), "/jobs.json", "--bind", str(out), "/out", "--unshare-all", "--die-with-parent", "--clearenv",
                    "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/tmp", "--setenv", "PYTHONPATH", "/room", "--setenv", "PYTHONDONTWRITEBYTECODE", "1", "--chdir", "/tmp",
                    "python3", "/speak.py", "/jobs.json", "/out"], check=True)
    return out, json.loads((out / "cuts.json").read_text())


def cut(path, at, before):
    """Keep one side of a recording, with 3 ms edges, cut where it is quietest: within 40 ms of at for the half after
    it, and in the 65 ms before at for the half before, which must end short of the next word (one that kept some of
    its first sound made another number of whatever was joined to it)."""
    first, last = (-0.07, -0.005) if before else (-0.04, 0.04)
    with wave.open(str(path)) as f:
        form, rate, x = f.getparams(), f.getframerate(), np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(float)
    step = rate // 500
    level = np.array([np.mean(x[max(0, k - step):k + step] ** 2) for k in range(int((at + first) * rate), int((at + last) * rate), step // 2)])
    k = int((at + first) * rate) + int(np.argmin(level)) * (step // 2)
    x = x[:k] if before else x[k:]
    edge = np.linspace(0, 1, int(0.003 * rate))
    x[:len(edge)] *= edge
    x[-len(edge):] *= edge[::-1]
    with wave.open(str(path), "wb") as f:
        f.setparams(form)
        f.writeframes(x.astype("<i2").tobytes())


def shaped(name, said, work, at, before):
    """One recording as it is heard, packed."""
    raw, trimmed, heard = said / f"{name}.wav", work / f"{name}-trimmed.wav", work / f"{name}-headset.wav"
    if at is None:
        subprocess.run(["sox", str(raw), str(trimmed), *TRIM], check=True)
        subprocess.run(["sox", str(trimmed), str(heard), "pad", str(PAD), str(PAD), *HEADSET, *LIMIT, "rate", "16000", "channels", "1"], check=True)
    else:   # the whole is heard through the headset first, so its halves are as loud as each other
        subprocess.run(["sox", str(raw), str(trimmed), *HEADSET, *LIMIT, "rate", "16000", "channels", "1"], check=True)
        cut(trimmed, at, before)
        subprocess.run(["sox", str(trimmed), str(heard), "pad", str(PAD), str(PAD)], check=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(heard), "-c:a", "libmp3lame", "-b:a", "32k", "-map_metadata", "-1", "-id3v2_version", "0", str(work / f"{name}.mp3")], check=True)
    with wave.open(str(heard)) as f:
        assert f.getnframes() > 0.2 * f.getframerate(), f"{name}: nothing was said"
    return (work / f"{name}.mp3").read_bytes()


def main():
    room, table = Path(sys.argv[1]).resolve(), json.loads((WEB / "game/voices.json").read_text())
    new = "--new" in sys.argv[2:]
    chosen = [a for a in sys.argv[2:] if a != "--new"] or list(table)
    jobs, kept = [], {}
    for speaker in chosen:
        voice = table[speaker]
        lines = [(name, text, None, None) for name, text in voice["lines"].items()] + (list(figures()) if speaker == "tanker" else [])
        for name, text, word, before in lines:
            kept[f"{speaker}.{name}"] = (speaker, name, before)
            if new and (WEB / "assets/voice" / speaker / f"{name}.mp3").exists():
                continue
            jobs.append({**{k: voice[k] for k in ("language", "accent", "voice", "pace") if k in voice}, "name": f"{speaker}.{name}", "text": text, **({"cut": word} if word else {}), **({"pace": UNHURRIED} if name.split("-")[0] in DIRECTIONS and speaker == "tanker" else {})})
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(4) as pool:
        work = Path(folder)
        said, cuts = spoken(room, jobs, work)

        packed = list(pool.map(lambda job: shaped(job["name"], said, work, cuts.get(job["name"]), kept[job["name"]][2]), jobs))
    for job, data in zip(jobs, packed):   # none is replaced until all are made
        speaker, name, _ = kept[job["name"]]
        out = WEB / "assets/voice" / speaker
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{name}.new").write_bytes(data)
        (out / f"{name}.new").replace(out / f"{name}.mp3")
    for speaker in chosen:
        for old in (WEB / "assets/voice" / speaker).glob("*.mp3"):
            if f"{speaker}.{old.stem}" not in kept:
                print(f"{speaker}/{old.name}: no line of ours", file=sys.stderr)
    print(f"{len(jobs)} recordings, {sum(map(len, packed))} bytes")


if __name__ == "__main__":
    main()
