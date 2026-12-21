"""Speech to text for HeyIsland: one place for how Whisper is called, used by heyisland.py and
tools/eval_speech.py, so what is measured is what runs.

What helps Whisper on short commands (measured with tools/eval_speech.py):
  - beam search (beam_size 5) on the accurate pass,
  - a prompt and hotwords with the names HeyIsland knows (sites, browsers, apps), so "Hotstar",
    "Brave" and "YouTube" come out spelled the way the commands expect,
  (Raising a quiet microphone, normalize=True, made no difference on the clips, so it is off.)
"""
import re

import numpy as np

import settings

MODELS = settings.MODELS
BASE_PROMPT = "Hey Island, open YouTube. Hey, what's the time?"


def vocabulary():
    """The names worth biasing Whisper towards, from the commands' sites, browsers and apps."""
    import commands
    names = [k for k in commands.SITES if len(k) > 2]
    names += [label for _cmds, _cls, label in commands.BROWSERS.values()]
    names += [k for k in commands.APPS if len(k) > 3]
    seen, out = set(), []
    for n in names:
        title = {"youtube": "YouTube", "github": "GitHub", "chatgpt": "ChatGPT", "linkedin": "LinkedIn",
                 "vs code": "VS Code"}.get(n, n.title())
        if title.lower() not in seen:
            seen.add(title.lower())
            out.append(title)
    return out[:40]


# No "Hey ..." sentences in the prompt: on TV noise Whisper sometimes writes the prompt back, and
# "Hey, what's the time?" coming out of a movie scene would be a command nobody gave.
COMMAND_PROMPT = "Open YouTube in Brave. Open Hotstar in Chrome. Pause the video. Next tab. Volume up."


def prompt(vocab=True):
    if vocab == "hey":                               # the first try, kept to compare in the eval
        return ("Hey Island, open YouTube in Brave. Hey, open Hotstar in Chrome. Hey, pause the video. "
                "Hey, what's the time?"), " ".join(vocabulary())
    if vocab == "hotwords":
        return None, " ".join(vocabulary())
    if not vocab:
        return BASE_PROMPT, None
    return COMMAND_PROMPT, " ".join(vocabulary())


def unrepeat(text):
    """ "Mute Mute" -> "Mute", "go to 20 minutes go to 20 minutes" -> "go to 20 minutes" (a Whisper loop)."""
    words = text.split()
    key = [re.sub(r"\W", "", w.lower()) for w in words]
    for size in range(1, len(words) // 2 + 1):
        if len(words) % size == 0 and key == key[:size] * (len(words) // size):
            return " ".join(words[:size]).rstrip(" .,!?") + ("." if text.endswith(".") else "")
    return text


def level(audio):
    """int16 audio as float32 in -1..1, a quiet microphone raised to a normal level (never lowered)."""
    x = audio.astype(np.float32) / 32768
    peak = float(np.max(np.abs(x))) if len(x) else 0.0
    if 0.003 < peak < 0.5:
        x = x * min(0.5 / peak, 8.0)
    return x


def transcribe(model, audio, beam_size=5, vocab=True, normalize=False, without_timestamps=True):
    text_prompt, hotwords = prompt(vocab)
    x = level(audio) if normalize else audio.astype(np.float32) / 32768
    segs, _ = model.transcribe(x, language="en", beam_size=beam_size, vad_filter=False,
                               condition_on_previous_text=False, initial_prompt=text_prompt,
                               hotwords=hotwords, without_timestamps=without_timestamps)
    text = re.sub(r"\s+", " ", " ".join(s.text for s in segs).strip())
    return unrepeat(text)
