"""Instant laptop commands. No AI, no network (except YouTube search/download).

handle(text) returns a short reply, or None when the text is not a command
(then HeyIsland treats it as a question).
"""
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
from datetime import datetime

import settings

DOWNLOADS = os.path.expanduser("~/Downloads")
YTDLP = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "yt-dlp")

# Defaults; config.toml [sites], [apps] and [browser] add to or replace these.
SITES = {
    "youtube": "https://www.youtube.com",
    "github": "https://github.com",
    "gmail": "https://mail.google.com",
    "google": "https://www.google.com",
    "maps": "https://maps.google.com",
}
APPS = {"terminal": "x-terminal-emulator", "files": "xdg-open ~", "vs code": "code", "code": "code"}
BROWSER = ["xdg-open"]
SEARCH_URL = "https://duckduckgo.com/?q={q}"


def configure(cfg):
    """Apply [sites], [apps] and [browser] from config.toml."""
    global BROWSER, SEARCH_URL
    SITES.update({k.lower(): v for k, v in cfg.get("sites", {}).items()})
    APPS.update({k.lower(): v for k, v in cfg.get("apps", {}).items()})
    cmd = cfg.get("browser", {}).get("command")
    if cmd:
        BROWSER = cmd.split()
    SEARCH_URL = cfg.get("browser", {}).get("search_url", SEARCH_URL)


try:
    configure(settings.load_config())
except Exception:          # a broken config must not stop the basic commands
    pass

WORDNUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10,
           "fifteen": 15, "twenty": 20, "thirty": 30, "sixty": 60}


class Failed(Exception):
    """A command was recognised but could not be done."""


def run(*cmd, wait=True):
    try:
        if wait:
            return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=20).stdout.strip()
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except (OSError, subprocess.SubprocessError):
        return ""
    return ""


def key(*keys):
    run("xdotool", "key", "--clearmodifiers", *keys)


def browser(url):
    run(*BROWSER, url, wait=False)


def number(text, default):
    m = re.search(r"\b(\d+)\b", text)
    if m:
        return int(m.group(1))
    for w, n in WORDNUM.items():
        if re.search(rf"\b{w}\b", text):
            return n
    return default


def youtube(query):
    vid = run(YTDLP, "--no-warnings", "--flat-playlist", "--print", "id", f"ytsearch1:{query}")
    if vid:
        browser(f"https://www.youtube.com/watch?v={vid.splitlines()[0]}")
        return f"Playing {query} on YouTube."
    browser("https://www.youtube.com/results?search_query=" + urllib.parse.quote(query))
    return f"Here are YouTube results for {query}."


def current_url():
    """Copy the address bar of the focused browser window."""
    key("ctrl+l")
    time.sleep(0.2)
    key("ctrl+c")
    time.sleep(0.2)
    key("Escape")
    url = run("xclip", "-o", "-selection", "clipboard")
    return url if url.startswith("http") else ""


def download(url):
    def job():
        subprocess.run([YTDLP, "-q", "--no-warnings", "-P", DOWNLOADS, url],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        run("notify-send", "HeyIsland", "Download finished")
    threading.Thread(target=job, daemon=True).start()


def open_thing(name):
    name = name.strip(" .")
    if name in SITES:
        browser(SITES[name])
        return f"Opening {name}."
    if re.fullmatch(r"[\w-]+(\s?dot\s?|\.)[a-z]{2,}(/\S*)?", name):
        browser("https://" + re.sub(r"\s?dot\s?", ".", name).replace(" ", ""))
        return f"Opening {name}."
    if name in APPS:
        run(*os.path.expanduser(APPS[name]).split(), wait=False)
        return f"Opening {name}."
    # An installed app by its file or menu name, e.g. "open celluloid", "open text editor"
    want = name.replace(" ", "")
    found = []
    for d in ("/usr/share/applications", os.path.expanduser("~/.local/share/applications"),
              "/var/lib/snapd/desktop/applications", "/var/lib/flatpak/exports/share/applications"):
        try:
            files = sorted(f for f in os.listdir(d) if f.endswith(".desktop"))
        except OSError:
            continue
        for f in files:
            label = ""
            try:
                for line in open(os.path.join(d, f), encoding="utf-8", errors="ignore"):
                    if line.startswith("Name="):
                        label = line[5:].strip().lower()
                        break
            except OSError:
                pass
            stem = f[:-8].lower().replace("-", "")
            if stem == want or stem.endswith("." + want) or label.replace(" ", "") == want:
                rank = 0                                  # exact
            elif want in stem or (len(want) > 3 and want in label.replace(" ", "")):
                rank = 1                                  # partial
            else:
                continue
            found.append((rank, len(stem), f[:-8], label))
    if found:
        _, _, app, label = min(found)
        run("gtk-launch", app, wait=False)
        return f"Opening {label or name}."
    return None


def handle(text):
    t = re.sub(r"[^\w\s.'-]", "", text.lower())
    t = re.sub(r"^(hey |ok )?(jarvis|island|hey island)\b,?\s*", "", t).strip(" .")
    t = re.sub(r"^(please |can you |could you )", "", t).strip()
    if not t:
        raise Failed("")        # only the wake phrase was heard

    # Media
    if re.fullmatch(r"(pause|stop)( (the )?(video|music|song|movie|it|playback))?", t):
        run("playerctl", "pause"); return "Paused."
    if re.fullmatch(r"(play|resume|continue)( (the )?(video|music|song|movie|it|playback))?", t):
        run("playerctl", "play"); return "Resuming."
    if re.fullmatch(r"(next|skip)( (video|song|track|one))?", t):
        run("playerctl", "next"); return "Next."
    if re.fullmatch(r"(previous|last|go back)( (video|song|track|one))", t) or t == "previous":
        run("playerctl", "previous"); return "Previous."
    if re.search(r"\b(skip|forward|fast forward)\b.*\bseconds?\b|\bforward\b", t) and "tab" not in t:
        n = number(t, 10); run("playerctl", "position", f"{n}+"); return f"Forward {n} seconds."
    if re.search(r"\b(rewind|back)\b.*\bseconds?\b|^rewind", t):
        n = number(t, 10); run("playerctl", "position", f"{n}-"); return f"Back {n} seconds."

    # Volume
    m = re.search(r"volume (to )?(\d+)", t)
    if m:
        run("pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{min(int(m.group(2)), 150)}%"); return "Done."
    if re.search(r"volume up|louder|increase (the )?volume", t):
        run("pactl", "set-sink-volume", "@DEFAULT_SINK@", "+10%"); return "Louder."
    if re.search(r"volume down|quieter|lower (the )?volume|decrease (the )?volume", t):
        run("pactl", "set-sink-volume", "@DEFAULT_SINK@", "-10%"); return "Quieter."
    if re.fullmatch(r"(un)?mute( (the )?(sound|volume|audio))?", t):
        run("pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"); return "Done."

    # Brightness
    if re.fullmatch(r"brightness up|brighter|increase (?:the )?brightness", t):
        if not shutil.which("brightnessctl"):
            raise Failed("brightnessctl is not installed.")
        run("brightnessctl", "set", "+10%"); return "Brighter."
    if re.fullmatch(r"brightness down|dimmer|lower (?:the )?brightness|decrease (?:the )?brightness", t):
        if not shutil.which("brightnessctl"):
            raise Failed("brightnessctl is not installed.")
        run("brightnessctl", "set", "10%-"); return "Dimmer."

    # Screenshot
    if re.fullmatch(r"(?:take (?:a )?)?screenshot", t):
        if not shutil.which("scrot"):
            raise Failed("Couldn't take a screenshot (is scrot installed?).")
        pictures = os.path.expanduser("~/Pictures")
        os.makedirs(pictures, exist_ok=True)
        out = os.path.join(pictures, f"screenshot-{datetime.now().strftime('%Y%m%d-%H%M%S')}.png")
        run("scrot", "-o", out)
        return f"Screenshot saved to {out}."

    # Scrolling and browser keys (act on the focused window)
    if re.search(r"scroll (to (the )?)?top", t):
        key("Home"); return "Top."
    if re.search(r"scroll (to (the )?)?bottom", t):
        key("End"); return "Bottom."
    if re.search(r"scroll down", t):
        key(*(["Page_Down"] * (3 if "lot" in t else 1))); return "Scrolling down."
    if re.search(r"scroll up", t):
        key(*(["Page_Up"] * (3 if "lot" in t else 1))); return "Scrolling up."
    keymap = [
        (r"(open )?(a )?new tab", "ctrl+t", "New tab."),
        (r"close (this |the )?tab", "ctrl+w", "Tab closed."),
        (r"next tab", "ctrl+Tab", "Next tab."),
        (r"previous tab|last tab", "ctrl+shift+Tab", "Previous tab."),
        (r"go back( a page)?|back page", "alt+Left", "Going back."),
        (r"go forward", "alt+Right", "Going forward."),
        (r"refresh|reload( (the )?page)?", "F5", "Refreshing."),
        (r"(full ?screen|exit full ?screen)", "f", "Done."),
        (r"close (this |the )?window", "alt+F4", "Window closed."),
    ]
    for pat, k, reply in keymap:
        if re.fullmatch(pat, t):
            key(k); return reply

    # YouTube
    m = re.fullmatch(r"(?:play|put on|search) (.+?) on youtube", t) or \
        re.fullmatch(r"youtube (?:search )?(?:for )?(.+)", t) or \
        re.fullmatch(r"play (?!it$|the video$|the music$)(.+)", t)
    if m:
        return youtube(m.group(1))

    # Downloads
    if re.search(r"download (this|the) (video|page|song)|download this", t):
        url = current_url()
        if not url:
            raise Failed("Couldn't read the link from the browser. Keep the browser in front.")
        download(url); return "Downloading it to your Downloads folder."

    # Web search
    m = re.fullmatch(r"(?:search|google|look up)(?: for)? (.+)", t)
    if m:
        browser(SEARCH_URL.format(q=urllib.parse.quote(m.group(1))))
        return f"Searching for {m.group(1)}."

    # Open / switch / close apps and sites
    m = re.fullmatch(r"(?:open|launch|start) (.+)", t)
    if m:
        reply = open_thing(m.group(1))
        if reply is None:
            raise Failed(f"No app or website called \"{m.group(1)}\".")
        return reply
    m = re.fullmatch(r"(?:switch to|go to|show) (.+)", t)
    if m:
        run("wmctrl", "-a", m.group(1)); return f"Switching to {m.group(1)}."
    m = re.fullmatch(r"(?:close|quit|kill) (.+)", t)
    if m and m.group(1) not in ("it",):
        run("wmctrl", "-c", m.group(1)); return f"Closing {m.group(1)}."

    # Small local answers
    if re.search(r"what('s| is) the time|what time is it", t):
        return datetime.now().strftime("It's %-I:%M %p.")
    if re.search(r"what('s| is) (the )?(date|day)|today's date", t):
        return datetime.now().strftime("It's %A, %-d %B.")
    return None
