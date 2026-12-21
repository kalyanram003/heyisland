"""Measure speech-to-text on recorded clips, so accuracy changes are checked, not guessed.

    .venv/bin/python tools/eval_speech.py CLIPS_DIR [--limit 120] [--variants current,beam5,vocab]

CLIPS_DIR holds 16 kHz mono WAV files and a labels.json:
    [{"file": "a.wav", "label": "open youtube in brave", "condition": "quiet", "negative": false}, ...]
"negative" clips have no command in them; null means not labelled yet (left out) (TV, talking): they must not turn into a command.
HEYISLAND_RECORD=1 makes HeyIsland save every sentence it hears in this format (see heyisland.py).

Prints, per variant: exact matches, word error rate, how often a negative clip came out as text
that starts with a command word, and the average time per clip.
"""
import argparse
import json
import random
import re
import sys
import time
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from faster_whisper import WhisperModel  # noqa: E402

import speech  # noqa: E402
from triggers import INTENT, trigger  # noqa: E402

NUMS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
        "eight": "8", "nine": "9", "ten": "10", "twelve": "12", "fifteen": "15", "twenty": "20", "thirty": "30",
        "forty": "40", "fifty": "50", "percent": "%", "%": "%"}


def norm(text):
    t = re.sub(r"[^\w\s%]", " ", text.lower().replace("%", " % "))
    words = [NUMS.get(w, w) for w in t.split()]
    words = [w for w in words if w not in ("hey", "island", "jarvis", "the", "a", "please")]
    return " ".join(words)


def wer(ref, hyp):
    r, h = ref.split(), hyp.split()
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)] / max(len(r), 1)


def load(path):
    with wave.open(str(path)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)


VARIANTS = {   # name: (model, options for speech.transcribe)
    "current": ("small.en", dict(beam_size=1, vocab=False, normalize=False, without_timestamps=False)),
    "beam5": ("small.en", dict(beam_size=5, vocab=False, normalize=False)),
    "vocab-hey": ("small.en", dict(beam_size=5, vocab="hey", normalize=False)),
    "hotwords": ("small.en", dict(beam_size=5, vocab="hotwords", normalize=True)),
    "vocab": ("small.en", dict(beam_size=5, vocab=True, normalize=False)),
    "vocab-norm": ("small.en", dict(beam_size=5, vocab=True, normalize=True)),
    "base-current": ("base.en", dict(beam_size=1, vocab=False, normalize=False, without_timestamps=False)),
    "base-vocab": ("base.en", dict(beam_size=1, vocab=True, normalize=True)),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clips")
    ap.add_argument("--limit", type=int, default=0, help="a fixed random sample of this many clips")
    ap.add_argument("--skip", type=int, default=0, help="leave out the first N of that sample (tuned on)")
    ap.add_argument("--variants", default="current,beam5,vocab,vocab-norm")
    ap.add_argument("--show", action="store_true", help="print every miss")
    a = ap.parse_args()
    root = Path(a.clips)
    items = [it for it in json.loads((root / "labels.json").read_text()) if it.get("negative") is not None]
    random.Random(7).shuffle(items)
    items = items[a.skip:a.skip + a.limit] if a.limit else items[a.skip:]
    models = {}
    for name in a.variants.split(","):
        size, opts = VARIANTS[name]
        if size not in models:
            models[size] = WhisperModel(size, device="cpu", compute_type="int8",
                                        download_root=str(speech.MODELS / "whisper"), cpu_threads=4)
        hit = n = neg = neg_bad = neg_trig = 0
        errs, secs = [], []
        for it in items:
            audio = load(root / it["file"])
            t0 = time.time()
            text = speech.transcribe(models[size], audio, **opts)
            secs.append(time.time() - t0)
            if it["negative"]:
                neg += 1
                if trigger(text, None) not in (None, ""):        # "Hey, ..." out of nowhere: a false command
                    neg_trig += 1
                if INTENT.match(norm(text)):
                    neg_bad += 1
                    if a.show:
                        print(f"  [{name}] negative {it['file']} -> {text!r}")
                continue
            n += 1
            ref, hyp = norm(it["label"]), norm(text)
            errs.append(wer(ref, hyp))
            if ref == hyp:
                hit += 1
            elif a.show:
                print(f"  [{name}] {it['condition']:5} {it['label']!r} -> {text!r}")
        print(f"{name:13} exact {hit}/{n} ({100 * hit / max(n, 1):.0f}%)  WER {100 * np.mean(errs):.1f}%  "
              f"negatives as commands {neg_bad}/{neg}  false triggers {neg_trig}/{neg}  {np.mean(secs):.2f} s/clip", flush=True)


if __name__ == "__main__":
    main()
