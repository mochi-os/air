# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
"""Speak lines with the downloaded speech models. build.py runs it in bubblewrap, with no network and
nothing of the home directory but the models and the packages:

speak.py JOBS.json OUT: each job is {name, language, accent, voice, text, pace, cut}, spoken to OUT/name.wav; a job
with cut, a word, gives where that word starts, in seconds, in OUT/cuts.json.
"""
import importlib.util
import json
import re
import sys
import types
import wave

import numpy as np
import torch
from loguru import logger

logger.remove()
torch.set_num_threads(4)
MODELS, WORDS = "/models/", "/room/misaki/data/"
# An order is not the preposition's weak form, the American softened t in altitude is lost through a headset, and
# fifty is not to be taken for fifteen.
SAID = {"american": {"up": "ˈʌp", "altitude": "ˈæltɪtˌud", "fifty": "fˈɪːfti"}, "british": {"up": "ˈʌp"}}
books, loaded = {}, {}


def english(text, accent):
    """English as the sounds the model reads, each word as its dictionary has it."""
    if accent not in books:
        which = {"american": "us", "british": "gb"}[accent]
        books[accent] = {**json.load(open(f"{WORDS}{which}_silver.json")), **json.load(open(f"{WORDS}{which}_gold.json")), "a": "ə", "the": "ðə", **SAID[accent]}

    def word(match):
        found = books[accent].get(match[0]) or books[accent].get(match[0].lower())
        found = found.get("DEFAULT") if isinstance(found, dict) else found
        assert found, f"no such word: {match[0]}"
        return found
    return re.sub(r"[A-Za-z']+", word, text)


def chinese(text):
    """Chinese as the model's own letters: its bopomofo and tone numbers."""
    from pypinyin import Style, lazy_pinyin
    table = eval(re.search(r"ZH_MAP = (\{.*?\})", open("/room/misaki/zh_frontend.py", encoding="utf8").read())[1], {"__builtins__": {}})
    out = ""
    for run in re.findall(r"[\u4e00-\u9fff]+|[^\u4e00-\u9fff]", text):
        if not re.match(r"[\u4e00-\u9fff]", run):
            out += {"，": ", ", "。": ". ", "！": "! "}.get(run, run)
            continue
        starts = lazy_pinyin(run, style=Style.INITIALS, strict=True)
        ends = lazy_pinyin(run, style=Style.FINALS_TONE3, strict=True, neutral_tone_with_five=True, tone_sandhi=True)
        for start, end in zip(starts, ends):
            sound, tone = end[:-1].replace("ü", "v"), end[-1]
            if sound == "i":
                sound = "ii" if start in ("z", "c", "s") else "iii" if start in ("zh", "ch", "sh", "r") else sound
            out += (table[start] if start else "") + table[sound] + tone
    return out


def kokoro(folder, file):
    if folder not in loaded:
        if "kokoro" not in sys.modules:   # the package's own __init__ pulls in what only its pipeline needs
            package = types.ModuleType("kokoro")
            package.__path__ = ["/room/kokoro"]
            sys.modules["kokoro"] = package
        from kokoro.model import KModel
        loaded[folder] = KModel(repo_id="local", config=f"{MODELS}{folder}/config.json", model=f"{MODELS}{folder}/{file}").eval()
    return loaded[folder]


def silero():
    if "silero" not in loaded:
        loaded["silero"] = torch.package.PackageImporter(f"{MODELS}silero/v5_cis_base.pt").load_pickle("tts_models", "model")
    return loaded["silero"]


def spoke(audio):
    """Whether a model said anything: now and then one gives silence, or no numbers at all, for a line it says well
    the next time."""
    return bool(np.isfinite(audio).all()) and np.abs(audio).max() > 0.05


def main():
    jobs, out, cuts = json.load(open(sys.argv[1])), sys.argv[2], {}
    for job in jobs:
        torch.manual_seed(job.get("seed", 1))
        if job["language"] == "russian":   # a + stands before each stressed vowel
            audio, rate = silero().apply_tts(text=job["text"], speaker=job["voice"], sample_rate=48000), 48000
        else:
            far = job["language"] == "chinese"
            folder, file = ("kokoro-zh", "kokoro-v1_1-zh.pth") if far else ("kokoro", "kokoro-v1_0.pth")
            say = chinese if far else lambda text: english(text, job["accent"])
            model, sounds, rate = kokoro(folder, file), say(job["text"]), 24000
            unknown = [c for c in sounds if c not in model.vocab]
            assert not unknown, (job["name"], unknown)
            style = torch.load(f"{MODELS}{folder}/{job['voice']}.pt", weights_only=True)[len(sounds) - 1]
            for turn in range(5):
                with torch.no_grad():
                    made = model(sounds, style, job.get("pace", 1), return_output=True)
                audio = np.asarray(made.audio, dtype=np.float32)
                if spoke(audio):
                    break
                print(f"{job['name']}: silent, said again ({int(np.isnan(audio).sum())} of {len(audio)} not numbers)", flush=True)
            if "cut" in job:   # each sound's length, in the model's own steps, the silence it opens with first
                before = len(say(job["text"][:job["text"].index(job["cut"])]))
                cuts[job["name"]] = float(made.pred_dur[:1 + before].sum()) * len(audio) / float(made.pred_dur.sum()) / rate
        audio = np.asarray(audio, dtype=np.float32)
        assert spoke(audio), f"{job['name']}: silent"
        samples = np.clip(audio, -1, 1)
        with wave.open(f"{out}/{job['name']}.wav", "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(rate)
            f.writeframes((samples * 32767).astype("<i2").tobytes())
    json.dump(cuts, open(f"{out}/cuts.json", "w"))


main()
