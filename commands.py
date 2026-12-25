"""Instant laptop commands. No AI, no network (except YouTube search/download).

handle(text) returns a short reply, or None when the text is not a command
(then HeyIsland treats it as a question).
"""
import difflib
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
from datetime import datetime

import settings
from triggers import unmishear

DOWNLOADS = os.path.expanduser("~/Downloads")
YTDLP = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "yt-dlp")

# Defaults; config.toml [sites], [apps] and [browser] add to or replace these.
SITES = {
    "youtube": "https://www.youtube.com",
    "github": "https://github.com",
    "gmail": "https://mail.google.com",
    "google": "https://www.google.com",
    "maps": "https://maps.google.com",
    "hotstar": "https://www.hotstar.com",
    "netflix": "https://www.netflix.com",
    "prime video": "https://www.primevideo.com",
    "instagram": "https://www.instagram.com",
    "twitter": "https://x.com",
    "linkedin": "https://www.linkedin.com",
    "reddit": "https://www.reddit.com",
    "amazon": "https://www.amazon.in",
    "flipkart": "https://www.flipkart.com",
    "chatgpt": "https://chatgpt.com",
}

# Browsers by spoken name: the commands to try (first installed wins) and the window class to raise.
BROWSERS = {
    "chrome": (["google-chrome", "google-chrome-stable", "/var/lib/flatpak/exports/bin/com.google.Chrome"],
               "google-chrome", "Chrome"),
    "brave": (["brave-browser", "brave", "/snap/bin/brave", "/var/lib/flatpak/exports/bin/com.brave.Browser"],
              "brave-browser", "Brave"),
    "firefox": (["firefox", "/snap/bin/firefox", "/var/lib/flatpak/exports/bin/org.mozilla.firefox"],
                "firefox", "Firefox"),
    "chromium": (["chromium", "chromium-browser", "/snap/bin/chromium"], "chromium", "Chromium"),
    "edge": (["microsoft-edge", "microsoft-edge-stable"], "microsoft-edge", "Edge"),
    "vivaldi": (["vivaldi", "vivaldi-stable"], "vivaldi", "Vivaldi"),
    "opera": (["opera"], "opera", "Opera"),
}
# What Whisper writes for them: "Google Chrome", "Chrome.", "Brave's", "Brave browser", "fire fox" ...
BROWSER_WORDS = (r"(?:the |my )?(?P<browser>(?:google )?chrome|chrom|crome|brave|braves|brave's|fire ?fox|"
                 r"chromium|(?:microsoft )?edge|vivaldi|opera)(?: browser)?")
LUCKY_URL = "https://duckduckgo.com/?q=%5C{q}"      # DuckDuckGo's "\" jumps to the first result
APPS = {"terminal": "x-terminal-emulator", "files": "xdg-open ~", "vs code": "code", "code": "code"}
FOLDERS = {"downloads": "~/Downloads", "documents": "~/Documents", "pictures": "~/Pictures", "music": "~/Music",
           "videos": "~/Videos", "desktop": "~/Desktop", "home": "~", "home folder": "~"}
BROWSER = ["xdg-open"]
LIKE_KEY = ""
SEARCH_URL = "https://duckduckgo.com/?q={q}"


def configure(cfg):
    """Apply [sites], [apps] and [browser] from config.toml."""
    global BROWSER, SEARCH_URL, LIKE_KEY
    SITES.update({k.lower(): v for k, v in cfg.get("sites", {}).items()})
    APPS.update({k.lower(): v for k, v in cfg.get("apps", {}).items()})
    cmd = cfg.get("browser", {}).get("command")
    if cmd:
        BROWSER = cmd.split()
    SEARCH_URL = cfg.get("browser", {}).get("search_url", SEARCH_URL)
    like_key = cfg.get("browser", {}).get("like_key", "")
    LIKE_KEY = like_key.strip() if isinstance(like_key, str) else ""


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


def window_exists(name):
    """Is there a window whose title (or class) has this in it? wmctrl -a says nothing either way."""
    out = run("wmctrl", "-lx").lower()
    return name.lower() in out

# ---------- windows (X11: wmctrl and xdotool) ----------
def list_windows():
    """[(id, wm_class, title)] of the open windows, oldest first."""
    out = []
    for line in run("wmctrl", "-lx").splitlines():
        parts = line.split(None, 4)
        if len(parts) >= 4:
            out.append((parts[0], parts[2], parts[4] if len(parts) > 4 else ""))
    return out


def active_window():
    wid = run("xdotool", "getactivewindow")
    return hex(int(wid)) if wid.isdigit() else None


def focus(wid):
    """Bring a window to the front (un-minimising it) and wait until it is, so keys go to it."""
    run("wmctrl", "-i", "-a", wid)
    for _ in range(10):
        if active_window() and int(active_window(), 16) == int(wid, 16):
            return True
        time.sleep(0.05)
    return False


def find_windows(name):
    """Windows of an app by its spoken name: a browser by its class, else a word in the class or title."""
    b = browser_name(name)
    if b:
        want = BROWSERS[b][1]
        return [w for w in list_windows() if want in w[1].lower()]
    want = name.lower().replace(" ", "")
    want = {"vscode": "code", "files": "thunar", "filemanager": "thunar"}.get(want, want)
    return [w for w in list_windows() if want in w[1].lower().replace("-", "") or name.lower() in w[2].lower()]


def target(name):
    """The window a command means: the one in front for "it"/"this window", else the app named."""
    if re.fullmatch(r"(it|this|that|this window|the window|window|current window|this app|the app)?", name):
        wid = active_window()
        if not wid:
            raise Failed("No window in front.")
        return [wid]
    found = find_windows(name)
    if not found:
        raise Failed(f"No {name} window is open.")
    return [w[0] for w in found]


def workarea():
    """(x, y, width, height) of the desktop without panels."""
    for line in run("wmctrl", "-d").splitlines():
        if "*" in line.split()[1:2]:
            m = re.search(r"WA: (\d+),(\d+) (\d+)x(\d+)", line)
            if m:
                return tuple(int(v) for v in m.groups())
    raise Failed("Couldn't read the screen size.")


def window_command(t):
    """Minimise, maximise, restore, bring back, close or snap a window by voice."""
    app = r"(?:the |my )?(?P<name>.*?)(?: window)?"
    m = re.fullmatch(rf"(?:minimi[sz]e|hide)(?: {app})?", t)
    if m and not re.fullmatch(r"all(?: windows)?|everything", m.group("name") or ""):
        for wid in target(m.group("name") or ""):
            run("xdotool", "windowminimize", wid)
        return "Minimised."
    m = re.fullmatch(rf"maximi[sz]e(?: {app})?", t)
    if m:
        wid = target(m.group("name") or "")[-1]
        run("wmctrl", "-i", "-r", wid, "-b", "add,maximized_vert,maximized_horz")
        focus(wid)
        return "Maximised."
    m = re.fullmatch(rf"(?:restore|unmaximi[sz]e|un-maximi[sz]e|un maximi[sz]e)(?: {app})?", t)
    if m:
        wid = target(m.group("name") or "")[-1]
        run("wmctrl", "-i", "-r", wid, "-b", "remove,maximized_vert,maximized_horz")
        return "Restored."
    m = re.fullmatch(rf"(?:bring back|bring up|show me) {app}", t)
    if m and m.group("name"):
        focus(target(m.group("name"))[-1])
        return f"Here's {m.group('name')}."
    m = re.fullmatch(rf"(?:move|snap|put) {app} (?:to )?(?:the )?(?P<side>left|right)(?: half| side)?", t)
    if m:
        wid = target(m.group("name"))[-1]
        x, y, w, h = workarea()
        half = w // 2
        run("wmctrl", "-i", "-r", wid, "-b", "remove,maximized_vert,maximized_horz")
        run("wmctrl", "-i", "-r", wid, "-e", f"0,{x if m.group('side') == 'left' else x + half},{y},{half},{h}")
        return f"Moved to the {m.group('side')}."
    return None


# ---------- browser keys, in the browser in front or one named ("close the tab in chrome") ----------
GO = r"(?:(?:switch|go|move|jump) to )?"
BROWSER_KEYS = [
    (r"(?:open )?(?:a )?new tab", "ctrl+t", "New tab."),
    (r"close tab", "ctrl+w", "Tab closed."),
    (GO + r"next tab", "ctrl+Tab", "Next tab."),
    (GO + r"previous tab", "ctrl+shift+Tab", "Previous tab."),
    (GO + r"first tab", "ctrl+1", "First tab."),
    (GO + r"last tab", "ctrl+9", "Last tab."),
    (r"reopen (?:last |closed )?tab|undo close tab", "ctrl+shift+t", "Tab reopened."),
    (r"(?:open )?(?:a )?new window", "ctrl+n", "New window."),
    (r"(?:open )?(?:a )?(?:new )?(?:private|incognito)(?: window| tab)?", "PRIVATE", "Private window."),
    (r"zoom in|make (?:it|page|text) bigger", "ctrl+plus", "Zoomed in."),
    (r"zoom out|make (?:it|page|text) smaller", "ctrl+minus", "Zoomed out."),
    (r"reset (?:zoom|size)|normal (?:zoom|size)|actual size", "ctrl+0", "Normal size."),
    (r"bookmark(?: page| it)?", "ctrl+d", "Bookmarked."),
    (r"(?:open |show )?(?:browser )?history", "ctrl+h", "History."),
    (r"go back(?: a page)?|back page", "alt+Left", "Going back."),
    (r"go forward(?: a page)?", "alt+Right", "Going forward."),
    (r"refresh(?: page)?|reload(?: page)?", "F5", "Refreshing."),
    (r"full ?screen window|window full ?screen|full ?screen browser", "F11", "Done."),
]


def browser_command(t):
    """Tab and page keys. "... in brave" brings Brave forward first; otherwise the browser in front."""
    name = None
    m = re.fullmatch(rf"(?P<cmd>.+?) (?:in|on) {BROWSER_WORDS}", t)
    if m and browser_name(m.group("browser")):
        name, t = browser_name(m.group("browser")), m.group("cmd")
    tt = re.sub(r"\b(?:the|this|current|that|my)\b ?", "", t).strip()
    find = re.fullmatch(r"find (?P<what>.+?) (?:on|in) (?:the |this )?page", t)
    match = next(((k, reply) for pat, k, reply in BROWSER_KEYS if re.fullmatch(pat, tt)), None)
    if not find and not match:
        return None                                  # not a browser key: "open youtube in brave" etc.
    wid = None
    if name:
        found = find_windows(name)
        if not found:
            raise Failed(f"{BROWSERS[name][2]} isn't open.")
        wid = found[-1][0]
        focus(wid)
    if find:
        key("ctrl+f")
        time.sleep(0.2)
        run("xdotool", "type", "--delay", "20", find.group("what"))
        return f"Finding {find.group('what')}."
    k, reply = match
    if k == "PRIVATE":
        front = next((w[1] for w in list_windows() if w[0] == (wid or active_window())), "")
        k = "ctrl+shift+p" if "firefox" in front.lower() else "ctrl+shift+n"
    key(k)
    return reply



def browser_name(spoken):
    """ "Google Chrome" -> "chrome", "brave's" -> "brave", "fire fox" -> "firefox"."""
    w = spoken.replace("'s", "").replace(" ", "")
    w = re.sub(r"^(google|microsoft)", "", w).removesuffix("browser")
    w = {"chrom": "chrome", "crome": "chrome", "braves": "brave"}.get(w, w)
    return w if w in BROWSERS else None


def raise_window(wm_class):
    """Bring a browser forward once its new tab is open (a running browser often opens it behind)."""
    def job():
        for _ in range(6):
            time.sleep(0.5)
            if subprocess.run(["wmctrl", "-x", "-a", wm_class], capture_output=True).returncode == 0:
                return
    threading.Thread(target=job, daemon=True).start()


def open_in(name, url):
    """Open url in the browser called name, and bring that browser to the front."""
    cmds, wm_class, label = BROWSERS[name]
    exe = next((c for c in cmds if shutil.which(c)), None)
    if not exe:
        raise Failed(f"{label} isn't installed.")
    run(exe, url, wait=False)
    raise_window(wm_class)


def site_url(name, fuzzy=True):
    """A site's address from its spoken name: a known site (even misheard), a domain, or None."""
    name = name.strip(" .")
    if name in SITES:
        return SITES[name]
    if re.fullmatch(r"[\w-]+(\s?dot\s?|\.)[a-z]{2,}(/\S*)?", name):
        return "https://" + re.sub(r"\s?dot\s?", ".", name).replace(" ", "")
    if not fuzzy:
        return None
    squashed = {k.replace(" ", ""): v for k, v in SITES.items()}
    near = difflib.get_close_matches(name.replace(" ", ""), squashed, n=1, cutoff=0.85)
    if near:                                         # "you tube", "hot star", "git hub", "netflics"
        return squashed[near[0]]
    return None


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
    name = re.sub(r"^(the|my) ", "", name.strip(" ."))
    folder = re.sub(r" folder$", "", name) if name != "home folder" else name
    if folder in FOLDERS and name not in SITES:
        run("xdg-open", os.path.expanduser(FOLDERS[folder]), wait=False)
        return f"Opening {folder}."
    url = site_url(name, fuzzy=False) if name not in APPS else None
    if url:
        browser(url)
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
    exact = [f for f in found if f[0] == 0]
    url = None if exact else site_url(name)          # an installed app beats a site that only sounds alike
    if url:
        browser(url)
        return f"Opening {name}."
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
    t = unmishear(t)

    # Media
    if re.fullmatch(r"what(?:'s|s| is) playing(?: now)?", t):
        if not shutil.which("playerctl"):
            raise Failed("playerctl is not installed.")
        info = run("playerctl", "metadata", "--format", "{{title}} - {{artist}}").strip(" -")
        if not info:
            raise Failed("Nothing is playing right now.")
        return info
    if re.fullmatch(r"(pause|stop)( (the )?(video|music|song|movie|it|playback))?", t):
        run("playerctl", "pause"); return "Paused."
    if re.fullmatch(r"(play|resume|continue)( (the )?(video|music|song|movie|it|playback))?", t):
        run("playerctl", "play"); return "Resuming."
    if re.fullmatch(r"(next|skip)( (video|song|track|one))?", t):
        run("playerctl", "next"); return "Next."
    if re.fullmatch(r"(previous|last|go back)( (video|song|track|one))", t) or t == "previous":
        run("playerctl", "previous"); return "Previous."
    if re.search(r"\b(skip|forward|fast forward)\b.*\bminutes?\b", t):
        n = number(t, 1) * 60; run("playerctl", "position", f"{n}+"); return f"Forward {n} seconds."
    if re.search(r"\b(skip|forward|fast forward)\b.*\bseconds?\b|\bforward\b", t) and "tab" not in t:
        n = number(t, 10); run("playerctl", "position", f"{n}+"); return f"Forward {n} seconds."
    if re.search(r"\b(rewind|back)\b.*\bseconds?\b|^rewind", t):
        n = number(t, 10); run("playerctl", "position", f"{n}-"); return f"Back {n} seconds."

    # Volume
    m = re.search(r"volume (to )?(\d+)", t)
    if m:
        run("pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{min(int(m.group(2)), 150)}%"); return "Done."
    m = re.fullmatch(r"(?P<dir>lower|decrease|reduce|turn down|raise|increase|turn up) (the )?volume by (?P<n>\w+)( percent| %)?", t)
    if m:
        n, up = number(m.group("n"), 10), m.group("dir") in ("raise", "increase", "turn up")
        run("pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{'+' if up else '-'}{n}%")
        return "Louder." if up else "Quieter."
    if re.search(r"volume up|louder|(increase|raise|turn up) (the )?volume", t):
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
        return "Screenshot saved to Pictures."

    # Scrolling and browser keys (act on the focused window)
    if t == "like this video":
        if not LIKE_KEY:
            raise Failed("Set like_key in [browser] in config.toml to your browser extension's Like shortcut.")
        if not shutil.which("xdotool"):
            raise Failed("xdotool is not installed.")
        key(LIKE_KEY)
        return "Like shortcut sent."

    if re.search(r"scroll (to (the )?)?top", t):
        key("Home"); return "Top."
    if re.search(r"scroll (to (the )?)?bottom", t):
        key("End"); return "Bottom."
    if re.search(r"scroll down", t):
        key(*(["Page_Down"] * (3 if "lot" in t else 1))); return "Scrolling down."
    if re.search(r"scroll up", t):
        key(*(["Page_Up"] * (3 if "lot" in t else 1))); return "Scrolling up."
    out = browser_command(t)
    if out is None:
        out = window_command(t)
    if out is not None:
        return out
    keymap = [
        (r"(open )?(a )?new tab", "ctrl+t", "New tab."),
        (r"close (this |the )?tab", "ctrl+w", "Tab closed."),
        (r"next tab", "ctrl+Tab", "Next tab."),
        (r"previous tab|last tab", "ctrl+shift+Tab", "Previous tab."),
        (r"go back( a page)?|back page", "alt+Left", "Going back."),
        (r"go forward", "alt+Right", "Going forward."),
        (r"refresh|reload( (the )?page)?", "F5", "Refreshing."),
        (r"exit full ?screen|leave full ?screen", "Escape", "Done."),
        (r"full ?screen", "f", "Done."),
        (r"reopen (the |that )?(last |closed )?tab|undo close tab", "ctrl+shift+t", "Tab reopened."),
        (r"undo( that| it)?", "ctrl+z", "Undone."),
        (r"redo( that| it)?", "ctrl+shift+z", "Redone."),
        (r"close (this |the )?window", "alt+F4", "Window closed."),
    ]
    for pat, k, reply in keymap:
        if re.fullmatch(pat, t):
            key(k); return reply
    if re.fullmatch(r"(?:minimi[sz]e all(?: windows)?|show(?: the)? desktop)", t):
        if shutil.which("wmctrl"):
            run("wmctrl", "-k", "on"); return "Showing desktop."
        if shutil.which("xdotool"):
            key("super+d"); return "Showing desktop."
        raise Failed("wmctrl or xdotool is needed to show the desktop.")
    m = re.fullmatch(r"(?:go to|switch to|open) tab (?:number )?(\w+)", t)
    if m and 1 <= number(m.group(1), 0) <= 9:
        n = number(m.group(1), 0); key(f"ctrl+{n}"); return f"Tab {n}."

    # YouTube
    m = re.fullmatch(r"(?:play|put on|search) (.+?) on youtube", t) or \
        re.fullmatch(r"youtube (?:search )?(?:for )?(.+)", t) or \
        re.fullmatch(r"play (?!it$|the video$|the music$)(.+)", t)
    if m:
        return youtube(m.group(1))

    # Downloads
    if re.fullmatch(r"open (?:the |my )?downloads(?: folder)?", t):
        if not shutil.which("xdg-open"):
            raise Failed("xdg-open is not installed.")
        run("xdg-open", DOWNLOADS, wait=False)
        return "Opening Downloads."
    if re.search(r"download (this|the) (video|page|song)|download this", t):
        url = current_url()
        if not url:
            raise Failed("Couldn't read the link from the browser. Keep the browser in front.")
        download(url); return "Downloading it to your Downloads folder."

    # Lock screen
    if re.fullmatch(r"lock(?: (?:the|my))? screen", t):
        if shutil.which("xflock4"):
            run("xflock4", wait=False); return "Locking the screen."
        if shutil.which("loginctl"):
            run("loginctl", "lock-session", wait=False); return "Locking the screen."
        raise Failed("No screen locker found (install xflock4 or loginctl).")

    # In a named browser: "open hotstar in chrome", "search for cricket score in brave"
    m = re.fullmatch(rf"(?P<verb>open|launch|start|go to|search|google|look up)(?: for)? (?P<what>.+?) "
                     rf"(?:in|on|with|using|from) {BROWSER_WORDS}", t)
    if m and browser_name(m.group("browser")):
        name, what = browser_name(m.group("browser")), m.group("what").strip(" .")
        label = BROWSERS[name][2]
        if m.group("verb") in ("search", "google", "look up"):
            open_in(name, SEARCH_URL.format(q=urllib.parse.quote(what)))
            return f"Searching for {what} in {label}."
        open_in(name, site_url(what) or LUCKY_URL.format(q=urllib.parse.quote(what)))
        return f"Opening {what} in {label}."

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
    m = re.fullmatch(rf"(?:switch to|go to|show) {BROWSER_WORDS}", t)
    if m and browser_name(m.group("browser")):
        name = browser_name(m.group("browser"))
        raise_window(BROWSERS[name][1])
        return f"Switching to {BROWSERS[name][2]}."
    m = re.fullmatch(r"(?:switch to|go to|show) (?:the |my )?(.+)", t)
    if m:
        if not window_exists(m.group(1)):
            raise Failed(f"No window called \"{m.group(1)}\".")
        run("wmctrl", "-a", m.group(1)); return f"Switching to {m.group(1)}."
    m = re.fullmatch(r"(?:close|quit|kill) (?:the |my )?(.+?)(?: window| app)?", t)
    if m and m.group(1) not in ("it",):
        for wid in target(m.group(1)):
            run("wmctrl", "-i", "-c", wid)
        return f"Closing {m.group(1)}."

    # Small local answers
    if re.search(r"what('s| is) the time|what time is it", t):
        return datetime.now().strftime("It's %-I:%M %p.")
    if re.search(r"what('s| is) (the )?(date|day)|today's date", t):
        return datetime.now().strftime("It's %A, %-d %B.")
    return None
