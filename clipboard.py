"""Clipboard history: the last few things you copied, kept in memory only.

    "what did i copy" / "show my clipboard"   opens a pop-up list above the clock (1 = newest):
                                              click one, or pick it with the arrow keys and Enter, to paste it
    "paste the second one"                    puts item 2 back on the clipboard and pastes it
    "copy the third one"                      only puts it on the clipboard
    "paste the link i copied"                 newest link (also: email, number, code)
    "clear my clipboard history"

Nothing is written to disk and nothing leaves the laptop (the pop-up gets the list through a
private file in the runtime folder, which lives in memory and is deleted as soon as it is read). Copies made by password managers
(KeePassXC, Bitwarden ...) are skipped, and the history is lost when HeyIsland stops.
"""
import json
import os
import re
import subprocess
import tempfile
import threading
import time
from collections import deque

ORDINALS = {"first": 1, "1st": 1, "one": 1, "last": 1, "latest": 1, "second": 2, "2nd": 2, "two": 2,
            "previous": 2, "third": 3, "3rd": 3, "three": 3, "fourth": 4, "4th": 4, "four": 4,
            "fifth": 5, "5th": 5, "five": 5}
KINDS = {
    "link": re.compile(r"https?://\S+|www\.\S+"),
    "email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"),
    "number": re.compile(r"^[\d\s+()-]{4,}$"),
    "code": re.compile(r"[{};=()<>]|\bdef |\bclass |\bimport |\bfunction "),
}
KIND_WORDS = {"link": "link", "url": "link", "address": "link", "website": "link", "email": "email",
              "mail": "email", "number": "number", "phone number": "number", "code": "code", "snippet": "code"}
SECRET_TARGETS = ("x-kde-passwordManagerHint", "PASSWORD")
IMAGE_TYPES = ("image/png", "image/jpeg")
TEXT_TYPES = ("UTF8_STRING", "STRING", "TEXT", "text/plain", "text/plain;charset=utf-8")
MAX_LEN = 20000


def hand_over(items):
    """Write the list for the pop-up to a private (0600) file in the runtime folder; island.py deletes it.
    A file, because 20 long copies don't fit in one island message."""
    fd, path = tempfile.mkstemp(prefix="heyisland-clip-", suffix=".json", dir=os.environ.get("XDG_RUNTIME_DIR"))
    with os.fdopen(fd, "w") as fh:
        json.dump(items, fh)
    return path


def preview(text, width=70):
    one = " ".join(text.split())
    return one if len(one) <= width else one[: width - 1] + "…"


class ClipboardHistory:
    def __init__(self, run, size=5, poll=1.0):
        self.run = run
        self.items = deque(maxlen=size)
        self.poll = poll
        self.enabled = True
        self._last = None
        self._ignore = None
        self._stop = threading.Event()
        self.paused = False          # while HeyIsland borrows the clipboard (copying selected files)
        self.image_at = 0            # when an image (like a copied screenshot) last landed on the clipboard
        self._had_image = None

    def configure(self, cfg):
        c = cfg.get("clipboard", {})
        self.enabled = c.get("enabled", True)
        size = max(1, min(int(c.get("keep", 5)), 20))
        if size != self.items.maxlen:
            self.items = deque(list(self.items)[:size], maxlen=size)
        if not self.enabled:
            self.items.clear()

    # ------------------------------------------------------------------ watcher
    def start(self):
        threading.Thread(target=self._watch, daemon=True).start()

    def stop(self):
        self._stop.set()

    def _watch(self):
        while not self._stop.wait(self.poll):
            if self.enabled and not self.paused:
                try:
                    self.check()
                except Exception:                 # one odd clipboard must not stop the history for good
                    pass

    def check(self):
        targets = (self.run("xclip", "-o", "-selection", "clipboard", "-t", "TARGETS") or "").split()
        has_image = any(t in targets for t in IMAGE_TYPES)
        if has_image and not self._had_image:
            self.image_at = 1 if self._had_image is None else time.time()   # 1: was there before HeyIsland started
        self._had_image = has_image
        if not any(t in targets for t in TEXT_TYPES) or any(s in targets for s in SECRET_TARGETS):
            return                                # an image, nothing, or a password: no text to keep
        text = self.run("xclip", "-o", "-selection", "clipboard", "-t", "UTF8_STRING")
        if not text or text == self._last:
            return
        self._last = text
        if text == self._ignore or len(text) > MAX_LEN or has_image:
            return
        self.add(text)

    def add(self, text):
        if text in self.items:
            self.items.remove(text)
        self.items.appendleft(text)

    def put(self, text):
        """Put text on the clipboard without adding it to the history again."""
        self._ignore = self._last = text
        p = subprocess.Popen(["xclip", "-selection", "clipboard"], stdin=subprocess.PIPE,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        p.communicate(text.encode())

    # ------------------------------------------------------------------ images and borrowing
    @staticmethod
    def _xclip_out(target):
        try:
            return subprocess.run(["xclip", "-o", "-selection", "clipboard", "-t", target],
                                  capture_output=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            return b""

    def image(self):
        """(name, bytes) of an image on the clipboard, or None."""
        for target, name, magic in (("image/png", "image.png", b"\x89PNG"), ("image/jpeg", "image.jpg", b"\xff\xd8")):
            data = self._xclip_out(target)
            if data.startswith(magic):
                return name, data
        return None

    def snapshot(self):
        """What is on the clipboard now, to put back later."""
        targets = self._xclip_out("TARGETS").decode(errors="ignore").split()
        for target in ("image/png", "UTF8_STRING", "text/plain", "STRING"):
            if target in targets:
                data = self._xclip_out(target)
                if data:
                    return target, data
        return None

    def restore(self, snap):
        if not snap:
            self.put("")
            return
        target, data = snap
        if target.startswith("image/"):
            p = subprocess.Popen(["xclip", "-selection", "clipboard", "-t", target], stdin=subprocess.PIPE,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            p.communicate(data)
        else:
            self.put(data.decode(errors="replace"))

    def find(self, kind):
        pat = KINDS[kind]
        return next((t for t in self.items if pat.search(t.strip())), None)

    # ------------------------------------------------------------------ voice
    def handle(self, t, key, failed):
        """Return a reply, an ("answer", title, text) tuple, or None."""
        if re.fullmatch(r"(what did i copy|(show|read|list|open) (me )?(my |the )?clipboard( history| list)?|"
                        r"clipboard( history)?|what('s| is) (in )?(on )?my clipboard( history)?|"
                        r"(paste|pick) (something )?from (my |the )?clipboard( history)?)", t):
            if not self.enabled:
                raise failed("Clipboard history is off in settings.")
            if not self.items:
                return ("answer", "Clipboard history", "Nothing copied yet.")
            return ("pick", "Clipboard history", list(self.items))

        if re.fullmatch(r"(clear|delete|forget|empty) (my |the )?clipboard( history)?", t):
            self.items.clear()
            return "Clipboard history cleared."

        m = re.fullmatch(r"(?P<verb>paste|copy) (?:the )?(?:number )?(?P<n>\w+)(?: one| item| thing| copy| clip)?"
                         r"(?: (?:i|that i) copied)?(?: from (?:my |the )?clipboard)?", t)
        if m and m.group("n") in ORDINALS:
            n = ORDINALS[m.group("n")]
            if n > len(self.items):
                raise failed(f"Only {len(self.items)} item{'s' if len(self.items) != 1 else ''} in the clipboard history.")
            return self._use(self.items[n - 1], m.group("verb"), key)

        m = re.fullmatch(r"(?P<verb>paste|copy) (?:the |my )?(?:last |latest )?(?P<k>phone number|\w+) (?:i|that i) copied"
                         r"(?: before| earlier| last)?", t)
        if m and m.group("k") in KIND_WORDS:
            kind = KIND_WORDS[m.group("k")]
            text = self.find(kind)
            if not text:
                raise failed(f"No {kind} in the clipboard history.")
            return self._use(text, m.group("verb"), key)
        return None

    def _use(self, text, verb, key):
        self.put(text)
        if verb == "paste":
            time.sleep(0.1)
            key("ctrl+v")
            return f"Pasted: {preview(text, 40)}"
        return f"Copied: {preview(text, 40)}"
