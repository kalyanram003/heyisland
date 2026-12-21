"""HeyIsland add-ons: routines, selected-text actions, screen and page questions, dev commands, app and git helpers,
notes, files, clipboard, phone.

handle(text) returns:
  None             not one of these features (HeyIsland tries the other commands next)
  "some text"      done; shown in the island with the green dot
  ASYNC            the feature runs in the background and updates the island itself
Raises commands.Failed when it is one of these features but cannot be done.
"""
import json
import os
import re
import signal
import subprocess
import threading
import time
import tomllib
from datetime import datetime, timedelta
from pathlib import Path

import httpx

import brain
import clipboard
import commands
import devtools
import files
import look
import phonelink
import settings
from brain import groq
from commands import Failed, key, run

CONFIG = settings.CONFIG
NOTES = settings.NOTES
STATE_DIR = settings.CONF_DIR
REMINDERS = settings.REMINDERS
LAST_RUN = settings.LAST_RUN
ASYNC = object()

WORDNUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
           "seven": 7, "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20,
           "twenty five": 25, "thirty": 30, "forty": 40, "forty five": 45, "sixty": 60, "half an": 0.5}


def expand(p):
    return Path(os.path.expanduser(p))


FILE_WORDS_RE = r"\b(file|files|photo|photos|picture|pictures|pic|pics|image|images|video|videos|document|documents|pdf|pdfs)\b"


class Features:
    def __init__(self, island, sound):
        self.island = island          # island(state, **kw)
        self.sound = sound            # sound(kind) with kind in tick/done/fail/alarm
        self.key = None
        self.lock = threading.Lock()
        self.files = files.Files(lambda *a, **k: run(*a, **k), Failed)
        self.clipboard = clipboard.ClipboardHistory(lambda *a, **k: run(*a, **k))
        self.devtools = devtools.DevTools(
            island, sound, lambda msgs: groq(msgs, self.key, max_tokens=700), lambda text: self.clipboard.put(text),
            lambda: self._find_project(self.project) if self.project else None, STATE_DIR / "app.log", Failed)
        self.reload()
        self.clipboard.start()
        threading.Thread(target=self._reminder_loop, daemon=True).start()

    # ------------------------------------------------------------------ setup
    def reload(self):
        try:
            self.cfg = settings.load_config()
        except (OSError, tomllib.TOMLDecodeError) as e:
            self.cfg = getattr(self, "cfg", {})
            return f"Settings error: {e}"
        commands.configure(self.cfg)
        self.models = brain.configure_models(self.cfg)
        self.files.configure(self.cfg, list(commands.SITES) + list(commands.APPS))
        self.clipboard.configure(self.cfg)
        self.devtools.configure(self.cfg)
        self.project = self.cfg.get("dev", {}).get("project", "")
        self.tg_token, self.tg_chat = self._telegram()
        self._cfg_mtime = self._mtime()
        return "Settings reloaded."

    @staticmethod
    def _mtime():
        """Settings and keys file times, so changes made in the app are picked up."""
        out = []
        for f in (CONFIG, settings.SECRETS):
            try:
                out.append(f.stat().st_mtime)
            except OSError:
                out.append(0)
        return tuple(out)

    def _reload_if_changed(self):
        """Pick up changes saved in the settings window without "reload settings"."""
        if self._mtime() != getattr(self, "_cfg_mtime", None):
            self.reload()

    def _telegram(self):
        token = settings.secret("TELEGRAM_BOT_TOKEN", self.cfg)
        chat = (settings.secret("TELEGRAM_CHAT_ID", self.cfg)
                or settings.secret("TELEGRAM_HOME_CHANNEL", self.cfg)        # Hermes Agent's name for it
                or (settings.secret("TELEGRAM_ALLOWED_USERS", self.cfg) or "").split(",")[0])
        return token, (chat or "").strip()

    # ------------------------------------------------------------------ entry
    def handle(self, text, brain_key, raw=None):
        self.key = brain_key
        self._reload_if_changed()
        t = re.sub(r"[^\w\s:'.,-]", "", text.lower()).strip(" .,")
        t = re.sub(r"^(please |can you |could you )", "", t)
        for fn in (self.settings, self.routines, self.phone, self.look, self.selection, self.dev, self.tools,
                   self.reminders, self.notes, self.inbox, self.clip, self.find_files):
            out = fn(t, raw or text)
            if out is not None:
                return out
        return None

    def settings(self, t, raw):
        if re.fullmatch(r"reload (the )?(settings|config)", t):
            msg = self.reload()
            if msg.startswith("Settings error"):
                raise Failed(msg)
            return msg
        m = re.fullmatch(r"(?:open|edit|show) (?:the |my )?(?:island |heyisland |jarvis )?(?P<page>[a-z]+(?: [a-z]+)? )?"
                         r"(?:settings|config)(?: window)?", t)
        if m:
            page = (m.group("page") or "").strip()
            page = {"routine": "routines", "phone": "phone", "dev": "dev", "app": "app", "git": "git"}.get(page, page)
            run("/usr/bin/python3", str(settings.HERE / "app.py"), "--settings", *([page] if page else []), wait=False)
            return "Opening HeyIsland settings."
        if re.fullmatch(r"(open|edit) (the |my )?(island |heyisland |jarvis )?(settings|config) file", t):
            run("xdg-open", str(CONFIG), wait=False)
            return "Opening the settings file."
        return None

    # ------------------------------------------------------------------ routines
    def routines(self, t, raw):
        for name, r in self.cfg.get("routines", {}).items():
            phrases = [p.lower() for p in r.get("say", [])] + [f"{name} mode"]
            if any(re.fullmatch(rf"(start |turn on |switch to |go to )?{re.escape(p)}( on)?", t) for p in phrases):
                return self._run_routine(name, r)
        return None

    def _run_routine(self, name, r):
        done = []
        if r.get("pause_media"):
            run("playerctl", "-a", "pause")
        for title in r.get("close_apps", []):
            for _ in range(5):
                if not run("wmctrl", "-c", title) and not self._window_exists(title):
                    break
            done.append(f"closed {title}")
        urls = r.get("open_urls", [])
        if urls:
            run(*commands.BROWSER, "--new-window", *urls, wait=False)
            done.append(f"{len(urls)} tabs")
        for app in r.get("open_apps", []):
            run(*app.split(), wait=False)
        if r.get("open_apps"):
            done.append(", ".join(r["open_apps"]))
        if "volume" in r:
            run("pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{int(r['volume'])}%")
            done.append(f"volume {r['volume']}%")
        if "do_not_disturb" in r:
            on = bool(r["do_not_disturb"])
            run("xfconf-query", "-c", "xfce4-notifyd", "-p", "/do-not-disturb", "-n", "-t", "bool",
                "-s", "true" if on else "false")
            done.append("do not disturb " + ("on" if on else "off"))
        if r.get("project"):
            self.project = r["project"]
        return f"{name.capitalize()} mode: " + (", ".join(done) or "done")

    @staticmethod
    def _window_exists(title):
        return title.lower() in run("wmctrl", "-l").lower()

    # ------------------------------------------------------------------ selected text
    SEL_ACTIONS = [
        (r"(explain|what does|what is) (this|that|the selection|the selected text|this error|this code)( mean| do)?",
         "explain", "Explain this clearly and briefly for a software developer. If it is an error, give the "
                    "most likely cause and the fix in 2-4 sentences."),
        (r"summari[sz]e (this|that|the selection|it)", "summary", "Summarise this in 2-3 short sentences."),
        (r"(fix|correct|check) (the )?(grammar|spelling)( of| in)?( this| that| it)?",
         "grammar", "Fix the grammar and spelling. Keep the wording, tone and meaning. Return only the corrected text."),
        (r"(make|keep) (this|it|that) (shorter|short|concise)|shorten (this|it|that)",
         "shorter", "Make this shorter and clearer, same meaning and tone. Return only the new text."),
        (r"(make|rewrite) (this|it|that) (more )?(professional|formal)|rewrite (this|it|that) professionally",
         "professional", "Rewrite this to sound professional and polite. Return only the new text."),
        (r"(make|rewrite) (this|it|that) (more )?(casual|friendly|simple|simpler)",
         "casual", "Rewrite this in simple, friendly language. Return only the new text."),
        (r"rewrite (this|it|that)", "rewrite", "Rewrite this to read better. Return only the new text."),
        (r"translate (this|it|that) (in)?to (?P<lang>[a-z]+)", "translate", "Translate this into {lang}. Return only the translation."),
        (r"(write a )?reply to (this|that|it)", "reply", "Write a short, polite reply to this message. Return only the reply."),
    ]

    def selection(self, t, raw):
        if re.fullmatch(r"paste (it|that|the result)", t):
            key("ctrl+v")
            return "Pasted."
        for pat, kind, instr in self.SEL_ACTIONS:
            m = re.fullmatch(pat, t)
            if not m:
                continue
            text = self._selected_text()
            if not text:
                raise Failed("Select some text first, then ask again.")
            if not self.key:
                raise Failed("This needs the Groq key.")
            instr = instr.format(lang=(m.groupdict().get("lang") or "").capitalize())
            threading.Thread(target=self._selection_job, args=(kind, instr, text), daemon=True).start()
            return ASYNC
        return None

    @staticmethod
    def _selected_text():
        sel = run("xclip", "-o", "-selection", "primary").strip()
        if not sel:
            sel = run("xclip", "-o", "-selection", "clipboard", "-t", "UTF8_STRING").strip()
        return sel[:6000]

    def _selection_job(self, kind, instr, text):
        self.island("thinking", text="Reading your selection")
        msgs = [{"role": "system", "content": "You help with selected text on a laptop. " + instr +
                 " Plain text only, no markdown."},
                {"role": "user", "content": text}]
        out = groq(msgs, self.key, max_tokens=900)
        if not out:
            self.sound("fail")
            self.island("fail", text="Couldn't reach Groq")
            return
        copy = kind not in ("explain", "summary")
        if copy:
            p = subprocess.Popen(["xclip", "-selection", "clipboard"], stdin=subprocess.PIPE)
            p.communicate(out.encode())
        self.sound("done")
        title = {"explain": "Explanation", "summary": "Summary"}.get(kind, kind.capitalize())
        self.island("answer", title=title + ("  ·  copied, say \"hey, paste it\"" if copy else ""), text=out)

    # ------------------------------------------------------------------ dev commands
    def dev(self, t, raw):
        m = re.fullmatch(r"(switch |change |set )?(the )?project( to)? (?P<name>.+)", t)
        if m:
            path = self._find_project(m.group("name"))
            if not path:
                raise Failed(f"No project folder called \"{m.group('name')}\".")
            self.project = path.name
            return f"Project: {path.name}"
        if re.fullmatch(r"(which|what) project( is (it|this))?|current project", t):
            return f"Project: {self.project or 'none set'}"
        if re.fullmatch(r"(show|open) (the )?(last )?(output|log|result)s?", t):
            run("xdg-open", str(LAST_RUN), wait=False)
            return "Opening the last output."
        cmds = self.cfg.get("dev", {}).get("commands", {})
        for phrase, cmd in cmds.items():
            if t == phrase.lower() or t == f"{phrase.lower()} in {self.project.lower()}":
                path = self._find_project(self.project)
                if not path:
                    raise Failed("No project set. Say \"hey, project <name>\".")
                shell = self._fill(cmd, path)
                if not shell:
                    raise Failed(f"Don't know how to {phrase} in {path.name}.")
                threading.Thread(target=self._dev_job, args=(phrase, shell, path), daemon=True).start()
                return ASYNC
        return None

    def _find_project(self, name):
        name = name.strip().lower().replace(" ", "")
        roots = self.cfg.get("dev", {}).get("project_roots", ["~/projects", "~/code"])
        best = None
        for root in roots:
            root = expand(root)
            if not root.is_dir():
                continue
            for d in root.iterdir():
                if not d.is_dir():
                    continue
                n = d.name.lower().replace("-", "").replace("_", "")
                if n == name.replace("-", "").replace("_", ""):
                    return d
                if best is None and name and name in n:
                    best = d
        return best

    @staticmethod
    def _fill(cmd, path):
        if (path / "mvnw").exists():
            tests, build = "./mvnw -q -B test", "./mvnw -q -B -DskipTests package"
        elif (path / "pom.xml").exists():
            tests, build = "mvn -q -B test", "mvn -q -B -DskipTests package"
        elif (path / "gradlew").exists():
            tests, build = "./gradlew test --console=plain", "./gradlew build -x test --console=plain"
        elif (path / "package.json").exists():
            tests, build = "npm test --silent", "npm run build --silent"
        else:
            tests = build = ""
        if ("{tests}" in cmd and not tests) or ("{build}" in cmd and not build):
            return ""
        return cmd.replace("{tests}", tests).replace("{build}", build)

    def _dev_job(self, phrase, shell, path):
        label = f"{phrase.capitalize()} · {path.name}"
        self.island("thinking", text=label)
        dev = self.cfg.get("dev", {})
        start = time.time()
        try:
            p = subprocess.Popen(["bash", "-lc", shell], cwd=path, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, start_new_session=True)
            out = p.communicate(timeout=float(dev.get("timeout_minutes", 20)) * 60)[0]
            code = p.returncode
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGTERM)      # the whole build (mvn, npm...), not only bash
            except OSError:
                pass
            out, code = (p.communicate()[0] or ""), -1
            out += "\n[timed out]"
        secs = time.time() - start
        LAST_RUN.write_text(f"$ cd {path}\n$ {shell}\n(exit {code}, {secs:.0f}s)\n\n{out}")
        summary = self._summarise(out, code)
        ok = code == 0
        text = f"{summary}  ({secs:.0f}s)"
        self.sound("done" if ok else "fail")
        if phrase.startswith("git") or phrase == "what changed":
            body = out.strip()[-1500:] or "Nothing to show."
            self.island("answer", title=label, text=body)
        else:
            self.island("done" if ok else "fail", text=f"{phrase.capitalize()}: {text}")
        if secs > dev.get("phone_if_longer_than_seconds", 60):
            self.send_phone(f"{'✅' if ok else '❌'} {label}\n{text}")

    @staticmethod
    def _summarise(out, code):
        m = re.findall(r"Tests run: (\d+), Failures: (\d+), Errors: (\d+), Skipped: (\d+)", out)
        if m:
            run_, fail, err, skip = map(int, m[-1])
            bad = fail + err
            return f"{run_ - bad - skip} passed, {bad} failed" + (f", {skip} skipped" if skip else "")
        m = re.search(r"(\d+) tests? completed(?:, (\d+) failed)?", out)
        if m:
            return f"{m.group(1)} tests, {m.group(2) or 0} failed"
        m = re.search(r"Tests?:\s+(.*)", out)               # jest / vitest
        if m:
            return m.group(1).strip()[:80]
        if "BUILD SUCCESSFUL" in out:
            return "build successful"
        if "BUILD FAILED" in out or "BUILD FAILURE" in out:
            return "build failed"
        if code == 0:
            return "done"
        lines = [line for line in out.strip().splitlines() if line.strip()]
        return ("failed: " + lines[-1][:80]) if lines else f"failed (exit {code})"

    # ------------------------------------------------------------------ reminders
    _WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6}
    _UNIT_RE = re.compile(
        r"(?:(?:and|,)\s+)*(?P<n>.+?)\s+(?P<unit>seconds?|secs?|minutes?|mins?|hours?|hrs?)(?P<half>\s+and\s+a\s+half)?(?=\s|$|,)"
    )

    @staticmethod
    def _fmt_time(ts):
        dt = datetime.fromtimestamp(ts)
        return f"{dt.hour % 12 or 12}:{dt.minute:02d} {'AM' if dt.hour < 12 else 'PM'}"

    def reminders(self, t, raw):
        if re.fullmatch(r"(cancel|clear|delete|stop) (all )?(the |my )?(timers?|reminders?|alarms?)", t):
            n = len(self._load())
            self._save([])
            return f"Cancelled {n} reminder{'s' if n != 1 else ''}."
        if re.fullmatch(r"(what are |show |list )?(my )?(timers|reminders)|any reminders", t):
            items = sorted(self._load(), key=lambda r: r["at"])
            if not items:
                return "No reminders."
            lines = [f"{self._fmt_time(r['at'])}  {r['what']}" for r in items[:6]]
            self.island("answer", title="Reminders", text="\n".join(lines))
            return ASYNC
        m = re.fullmatch(r"(?:set )?(?:a )?timer (?:for )?(?P<dur>.+?)(?: for (?P<what>.+))?", t) or \
            re.fullmatch(r"(?:set |start )?(?:a |an )?(?P<dur>\w+[ -](?:seconds?|minutes?|mins?|hours?)) timer(?: for (?P<what>.+))?", t) or \
            re.fullmatch(r"remind me (?:to (?P<what>.+?) )?in (?P<dur>.+?)(?: to (?P<what2>.+))?", t)
        if m:
            secs = self._duration_secs(m.group("dur"))
            if secs is None:
                raise Failed("Didn't catch how long.")
            what = (m.groupdict().get("what") or m.groupdict().get("what2") or "Timer").strip(" .")
            at = time.time() + secs
            self._add(at, what)
            return f"Reminder at {self._fmt_time(at)}: {what}"
        m = re.fullmatch(
            r"remind me (?:to (?P<what>.+?) )?"
            r"(?:(?:(?P<day>today|tomorrow)|on (?P<weekday>monday|tuesday|wednesday|thursday|friday|saturday|sunday)) )?"
            r"at (?P<time>noon|midnight|\d{1,2}(?:[: ]\d{2})? ?(?:am|pm|a\.m\.|p\.m\.)?)(?: to (?P<what2>.+))?",
            t,
        )
        if m:
            at = self._clock(m.group("time"), day=m.group("day") or m.group("weekday"))
            if at is None:
                raise Failed("Didn't catch the time.")
            what = (m.group("what") or m.group("what2") or "Reminder").strip(" .")
            self._add(at, what)
            return f"Reminder at {self._fmt_time(at)}: {what}"
        return None

    @classmethod
    def _duration_secs(cls, s):
        pos = 0
        total = 0.0
        s = s.strip()
        for m in cls._UNIT_RE.finditer(s):
            if s[pos:m.start()].strip(" ,"):
                return None
            n_str = re.sub(r"^(?:and|,)\s*", "", m.group("n").strip())
            n = cls._number(n_str)
            if n is None:
                return None
            if m.group("half"):
                n += 0.5
            unit = m.group("unit")
            mult = 3600 if unit.startswith(("hour", "hr")) else 60 if unit.startswith("min") else 1
            total += n * mult
            pos = m.end()
        if pos == 0 or s[pos:].strip(" ,"):
            return None
        return total

    @staticmethod
    def _number(s):
        s = s.strip()
        if re.fullmatch(r"\d+(\.\d+)?", s):
            return float(s)
        if s in WORDNUM:
            return WORDNUM[s]
        m = re.fullmatch(r"(\d+|[a-z ]+?) and a half", s)
        if m:
            base = Features._number(m.group(1))
            return base + 0.5 if base is not None else None
        return None

    @classmethod
    def _clock(cls, s, day=None):
        s = s.strip().lower()
        if s == "noon":
            h, mi, ap = 12, 0, "pm"
        elif s == "midnight":
            h, mi, ap = 0, 0, "am"
        else:
            s = s.replace(".", "").replace(" ", ":", 1) if re.match(r"\d{1,2} \d{2}", s) else s.replace(".", "")
            m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))? ?(am|pm)?", s.strip())
            if not m:
                return None
            h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
            if mi > 59 or (ap and not 1 <= h <= 12) or (not ap and h > 23):
                return None
            if ap == "pm" and h < 12:
                h += 12
            if ap == "am" and h == 12:
                h = 0
        now = datetime.now()
        at = now.replace(hour=h % 24, minute=mi, second=0, microsecond=0)
        if day == "tomorrow":
            at += timedelta(days=1)
        elif day in cls._WEEKDAYS:
            at += timedelta(days=(cls._WEEKDAYS[day] - now.weekday()) % 7)
            if not ap and at <= now and h < 12:
                at += timedelta(hours=12)
            if at <= now:
                at += timedelta(days=7)
        else:
            if not ap and at <= now and h < 12:
                at += timedelta(hours=12)                         # "at 5" in the afternoon means 5 pm
            if at <= now:
                at += timedelta(days=1)
        return at.timestamp()

    def _load(self):
        try:
            return json.loads(REMINDERS.read_text())
        except (OSError, ValueError):
            return []

    def _save(self, items):
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = REMINDERS.with_name(REMINDERS.name + ".tmp")
        tmp.write_text(json.dumps(items))
        tmp.replace(REMINDERS)                  # all or nothing: a crash mid-write never empties the file

    def _add(self, at, what):
        with self.lock:
            items = self._load()
            items.append({"at": at, "what": what})
            self._save(items)

    def _reminder_loop(self):
        first = True
        while True:
            now = time.time()
            with self.lock:
                items = self._load()
                due = [r for r in items if r["at"] <= now]
                if due:
                    self._save([r for r in items if r["at"] > now])
            for r in due:
                missed = now - r["at"] > 90
                when = datetime.fromtimestamp(r["at"]).strftime("%-I:%M %p")
                title = f"Reminder · {when}" + (" (missed while HeyIsland was off)" if missed and first else "")
                self.sound("alarm")
                self.island("answer", title=title, text=r["what"].capitalize())
                run("notify-send", "-u", "critical", "-a", "HeyIsland", "⏰ Reminder", r["what"], wait=False)
                if self.cfg.get("phone", {}).get("reminders_to_phone", True):
                    self.send_phone(f"⏰ Reminder ({when}): {r['what']}")
            first = False
            time.sleep(5)

    # ------------------------------------------------------------------ notes
    def notes(self, t, raw):
        m = re.fullmatch(r"(?:take a |make a |add a )?note(?: that)?[:,]? (?P<n>.+)|remember (?:that )?(?P<n2>.+)", t)
        if m:
            note = (m.group("n") or m.group("n2")).strip()
            raw_note = re.split(r"(?i)\bnote(?: that)?[:,]?\s|\bremember (?:that )?", raw, maxsplit=1)
            note = raw_note[-1].strip(" .") if len(raw_note) > 1 else note
            with NOTES.open("a") as fh:
                fh.write(f"- {datetime.now().strftime('%d %b %H:%M')}  {note}\n")
            return "Noted."
        if re.fullmatch(r"(read|show|what are|list) (me )?(my )?notes", t):
            lines = NOTES.read_text().strip().splitlines()[-8:] if NOTES.exists() else []
            self.island("answer", title="Notes", text="\n".join(lines) or "No notes yet.")
            return ASYNC
        if re.fullmatch(r"open (my )?notes", t):
            NOTES.touch()
            run("xdg-open", str(NOTES), wait=False)
            return "Opening notes."
        if re.fullmatch(r"send (my )?notes to (my )?phone", t):
            text = NOTES.read_text().strip() if NOTES.exists() else ""
            if not text:
                raise Failed("No notes yet.")
            self._phone_or_fail("📝 Notes\n" + text[-3500:])
            return "Notes sent to your phone."
        return None

    # ------------------------------------------------------------------ app and git helpers
    def tools(self, t, raw):
        start = lambda fn, *a: threading.Thread(target=fn, args=a, daemon=True).start()  # noqa: E731
        out = self.devtools.handle(t, self.key, start)
        if out == devtools.ASYNC:
            return ASYNC
        if isinstance(out, tuple):
            if out[0] == "browser":
                commands.browser(out[1])
                return f"Opening {out[1]}."
            self.island("answer", title=out[1], text=out[2])
            return ASYNC
        return out

    # ------------------------------------------------------------------ screen and page
    def _section(self, name):
        return {**look.DEFAULTS[name], **self.cfg.get(name, {})}

    def look(self, t, raw):
        if re.fullmatch(r"find .+ (?:on|in) (?:the |this )?page(?: (?:in|on) .+)?", t):
            return None                       # Ctrl+F in the browser (commands.py), not a question for the AI
        if look.is_screen_question(t):
            if not self.key:
                raise Failed("This needs the Groq key.")
            whole = bool(re.search(r"\b(whole|entire|full) screen\b", t))
            threading.Thread(target=self._screen_job, args=(raw, whole), daemon=True).start()
            return ASYNC
        kind = look.page_intent(t)
        if kind:
            if not self.key:
                raise Failed("This needs the Groq key.")
            url = self._browser_url()
            if not url:
                raise Failed("Keep the browser in front, on the page you mean.")
            threading.Thread(target=self._page_job, args=(kind, raw, url), daemon=True).start()
            return ASYNC
        return None

    def _screen_job(self, question, whole):
        cfg = self._section("screen")
        self.island("thinking", text="Looking at your screen")
        jpeg = look.screenshot(whole or cfg.get("capture") == "screen")
        if not jpeg:
            self.sound("fail")
            self.island("fail", text="Couldn't take a screenshot (is scrot installed?)")
            return
        out = look.ask_image(question, jpeg, self.key, cfg.get("instructions", ""), model=self.models["vision"])
        if not out:
            self.sound("fail")
            self.island("fail", text="Couldn't reach Groq")
            return
        self.sound("done")
        self.island("answer", title="Your screen", text=out)

    def _page_job(self, kind, question, url):
        cfg = self._section("page")
        self.island("thinking", text="Reading the page")
        try:
            title, text = look.fetch_page(url)
        except Exception:
            title, text = "", ""
        if len(text) < 500:                     # signed-in or script-built page: copy what the browser shows
            old = run("xclip", "-o", "-selection", "clipboard", "-t", "UTF8_STRING")
            key("ctrl+a")
            time.sleep(0.2)
            key("ctrl+c")
            time.sleep(0.3)
            copied = run("xclip", "-o", "-selection", "clipboard", "-t", "UTF8_STRING")
            self.clipboard.put(old)
            if len(copied) > len(text):
                text = copied
        if len(text) < 80:
            self.sound("fail")
            self.island("fail", text="Couldn't read this page")
            return
        text = text[: int(cfg.get("max_chars", 14000))]
        if kind == "summary":
            instr = cfg.get("summary_instructions", "")
            ask = "Summarise this page."
        else:
            instr = "Answer the question using only this page. If the page doesn't say, say so."
            ask = question
        out = groq([{"role": "system", "content": f"{instr} Plain text, no markdown.\n\nPage: {title}\n{url}\n\n{text}"},
                    {"role": "user", "content": ask}], self.key, max_tokens=600)
        if not out:
            self.sound("fail")
            self.island("fail", text="Couldn't reach Groq")
            return
        self.sound("done")
        self.island("answer", title=(title or "This page")[:60], text=out)

    # ------------------------------------------------------------------ clipboard
    def clip(self, t, raw):
        out = self.clipboard.handle(t, key, Failed)
        if isinstance(out, tuple):
            kind, title, body = out
            if kind == "pick":
                self.island("pick", title=title, file=clipboard.hand_over(body))
            else:
                self.island("answer", title=title, text=body)
            return ASYNC
        return out

    # ------------------------------------------------------------------ files
    def find_files(self, t, raw):
        out = self.files.handle(t)
        if isinstance(out, tuple):
            _, title, text = out
            self.island("answer", title=title, text=text)
            return ASYNC
        return out

    # ------------------------------------------------------------------ phone
    # ------------------------------------------------------------------ laptop -> phone
    PHONE = r"(?:my |the )?(?:phone|mobile|telegram|iphone)"
    CAPTION = r"(?: (?:saying|with (?:the |a )?(?:caption|message|note|text))(?: that)? (?P<cap>.+))?"
    FILE_WORDS = (r"(?:one|ones|file|files|photo|photos|picture|pictures|pic|pics|image|images|video|videos|"
                  r"document|documents|pdf|pdfs|item|items)")
    SELECTED = re.compile(rf"(?:this|that|it|these|those|(?:the |my )?selected|the highlighted)(?: {FILE_WORDS})?"
                          rf"|(?:the |my )?selected {FILE_WORDS}")
    RECENT_SHOT = re.compile(r"(?:this|that|my) screen ?shot|the screen ?shot (?:that )?i (?:just )?(?:took|taken|copied)"
                             r"|(?:the |my )?(?:copied|clipboard) (?:image|picture|photo|screen ?shot)"
                             r"|the (?:image|picture|photo|screen ?shot) i (?:just )?copied")
    SCREEN_WORDS = re.compile(r"(a |the )?(screenshot|screen ?shot|screen|picture of (my |the )?screen)"
                              r"( of (my |the )?(whole |entire |full )?screen)?|my (whole |entire |full )?screen")
    WINDOW_WORDS = re.compile(r"(a screenshot of )?(this|the|my) (window|app)")
    FILE_MANAGERS = {"thunar", "nemo", "nautilus", "org.gnome.nautilus", "caja", "pcmanfm", "pcmanfm-qt", "dolphin",
                     "xfdesktop", "desktop_window"}

    def phone(self, t, raw):
        if re.fullmatch(r"send (my )?notes to (my )?phone", t):
            return None                                  # handled by notes()
        P = self.PHONE
        # a box to type the message: "send a message to my phone"
        if re.fullmatch(rf"(?:send|write|type|compose) (?:a |an )?(?:custom |new |long )?(?:message|text|note) to {P}"
                        rf"|(?:message|text) {P}", t):
            self._need_phone()
            threading.Thread(target=self._compose, daemon=True).start()
            return ASYNC
        # a spoken message: "message my phone I'll be late", "send to my phone buy milk"
        m = re.fullmatch(rf"(?:message|text|tell) {P}(?: saying| that)? (?P<msg>.+)"
                         rf"|send (?:a |an )?(?:message |text |note )?to {P}(?: saying| that)? (?P<msg2>.+)"
                         rf"|send (?:a |an )?(?:message|text|note) to {P} (?:saying|that) (?P<msg3>.+)", t)
        if m:
            msg = self._spoken_message(raw, m.group("msg") or m.group("msg2") or m.group("msg3"))
            self._phone_or_fail(msg)
            return f"Sent to your phone: {msg[:90]}"
        m = re.fullmatch(rf"send (?P<what>.+?) to {P}{self.CAPTION}", t)
        if not m:
            return None
        what = m.group("what")
        cap = self._spoken_caption(raw) if m.group("cap") else ""
        sent = self._phone_media(what, cap)
        if sent is not None:
            return sent
        if what in ("this", "that", "it", "the selection", "the selected text", "this text"):
            content = self._selected_text()
            if not content:
                content = self._browser_url()
            if not content:
                raise Failed("Select text or a file first, or say \"send a message to my phone\" to type one.")
        elif re.fullmatch(r"(the |this )?(link|page|url|tab|website|video)", what):
            content = self._browser_url()
            if not content:
                raise Failed("Couldn't read the link. Keep the browser in front.")
        elif what in ("the clipboard", "clipboard", "what i copied", "the thing i copied"):
            content = run("xclip", "-o", "-selection", "clipboard", "-t", "UTF8_STRING")
            if not content:
                image = self.clipboard.image()
                if image:
                    self._need_phone()
                    threading.Thread(target=self._send_image, args=(image, cap), daemon=True).start()
                    return ASYNC
                raise Failed("The clipboard is empty.")
        else:
            content = self._spoken_message(raw, what, before_phone=True)
            self._phone_or_fail(content + (f"\n{cap}" if cap else ""))
            return f"Sent to your phone: {content[:90]}"
        self._phone_or_fail("📎 " + content[:3800] + (f"\n{cap}" if cap else ""))
        return "Sent to your phone."

    @staticmethod
    def _spoken_message(raw, fallback, before_phone=False):
        """The message as it was said (capitals and punctuation kept), from the raw words."""
        if before_phone:
            m = re.search(r"(?i)\bsend\s+(.+?)\s+to\s+(?:my\s+|the\s+)?(?:phone|mobile|telegram|iphone)\b", raw)
        else:
            m = re.search(r"(?i)\b(?:phone|mobile|telegram|iphone)\b[\s,:.-]*(?:(?:saying|that)\b[\s,:-]*)?(.+)$", raw)
        msg = (m.group(1) if m else fallback).strip()
        return msg[:3800] or fallback

    @staticmethod
    def _spoken_caption(raw):
        m = re.search(r"(?i)\b(?:saying|with\s+(?:the\s+|a\s+)?(?:caption|message|note|text))\b[\s,:-]*(?:that\s+)?(.+)$", raw)
        return m.group(1).strip()[:1000] if m else ""

    def _phone_media(self, what, cap=""):
        """Send a screenshot or files. Returns ASYNC, raises Failed, or None if `what` is just text."""
        if self.WINDOW_WORDS.fullmatch(what) or self.SCREEN_WORDS.fullmatch(what):
            whole = not self.WINDOW_WORDS.fullmatch(what)
            self._need_phone()
            threading.Thread(target=self._send_screenshot, args=(whole, cap), daemon=True).start()
            return ASYNC
        if self.RECENT_SHOT.fullmatch(what):
            return self._send_recent_screenshot(cap)
        paths = None
        if re.fullmatch(r"(the |my )?(last|latest|newest) (screenshot|screen ?shot)", what):
            path = self._latest_saved_screenshot()
            if not path:
                raise Failed("No screenshot found in Pictures.")
            paths = [path]
        elif re.fullmatch(r"(the |my )?(last|latest|newest) (download|downloaded file|file i downloaded)", what):
            path = files.latest(Path.home() / "Downloads")
            if not path:
                raise Failed("Downloads is empty.")
            paths = [path]
        elif self.SELECTED.fullmatch(what):
            paths = self._selected_files()
            if paths is None:                       # no file manager in front
                if re.search(FILE_WORDS_RE, what):
                    raise Failed("Select it in the file manager first, and keep that window in front.")
                return None                         # "send this to my phone": selected text or the link
            paths = [p for p in paths if p.is_file()]
            if not paths:
                raise Failed("Nothing selected. Select a file in the file manager first (folders can't be sent).")
        else:
            m = re.fullmatch(r"(?:the )?files? (?:called |named )?(?P<q>.+)|my (?P<q2>.+)", what)
            if not m:
                return None
            q = m.group("q") or m.group("q2")
            if m.group("q2") and len(q.split()) > 3:
                return None                         # "send my address is ... to my phone": that's a message
            tokens, kind = files.parse_query(q)
            found = self.files._search(tokens, kind) if (tokens or kind) else []
            if not found:
                if m.group("q2") and not kind:
                    return None                     # not a file: send the words
                raise Failed(f"Couldn't find a file called \"{q}\".")
            if found[0].is_dir():
                raise Failed(f"{found[0].name} is a folder. Name a file inside it.")
            paths = [found[0]]
        self._need_phone()
        threading.Thread(target=self._send_files, args=(paths[:10], cap), daemon=True).start()
        return ASYNC

    def _need_phone(self):
        if not (self.cfg.get("phone", {}).get("enabled", True) and self.tg_token and self.tg_chat):
            raise Failed("Set up your phone first: open HeyIsland → Phone.")

    # what is selected / just taken
    @staticmethod
    def _active_class():
        wid = run("xdotool", "getactivewindow")
        if not wid:
            return set()
        return {c.lower() for c in re.findall(r'"([^"]*)"', run("xprop", "-id", wid, "WM_CLASS"))}

    def _selected_files(self):
        """Files selected in the file manager in front (by copying them), or None if no file manager is in front."""
        if not self._active_class() & self.FILE_MANAGERS:
            return None
        before = self.clipboard.snapshot()
        self.clipboard.paused = True
        mark = f"heyisland-{time.time_ns()}"
        try:
            self.clipboard.put(mark)                # so an old copy is never mistaken for the selection
            time.sleep(0.05)
            key("ctrl+c")
            for _ in range(15):
                time.sleep(0.1)
                for target in ("text/uri-list", "x-special/gnome-copied-files", "UTF8_STRING"):
                    got = run("xclip", "-o", "-selection", "clipboard", "-t", target)
                    if got and got != mark:
                        paths = files.copied_paths(got)
                        if paths:
                            return paths
            return []
        finally:
            self.clipboard.restore(before)          # put back what you had copied
            self.clipboard.paused = False

    @staticmethod
    def _latest_saved_screenshot():
        home = Path.home()
        return (files.latest(home / "Pictures" / "Screenshots", files.TYPES["image"])
                or files.latest(home / "Pictures", files.TYPES["image"], "screenshot"))

    def _send_recent_screenshot(self, cap):
        """The screenshot you just took: copied to the clipboard or saved, whichever is newer."""
        saved = self._latest_saved_screenshot()
        saved_at = saved.stat().st_mtime if saved else 0
        image = self.clipboard.image() if self.clipboard.image_at else None
        if image and self.clipboard.image_at >= saved_at:
            self._need_phone()
            threading.Thread(target=self._send_image, args=(image, cap), daemon=True).start()
            return ASYNC
        if saved:
            self._need_phone()
            threading.Thread(target=self._send_files, args=([saved], cap), daemon=True).start()
            return ASYNC
        if image:
            self._need_phone()
            threading.Thread(target=self._send_image, args=(image, cap), daemon=True).start()
            return ASYNC
        raise Failed("No screenshot yet. Take one (Print Screen), or say \"send a screenshot to my phone\".")

    # sending (background)
    def _send_screenshot(self, whole, cap=""):
        self.island("thinking", text="Sending a screenshot to your phone")
        jpeg = look.screenshot(whole)
        ok = bool(jpeg) and self.send_phone_file("screenshot.jpg", jpeg, cap or "🖥 Screenshot from your laptop", photo=True)
        self.sound("done" if ok else "fail")
        self.island("done" if ok else "fail", text="Screenshot sent to your phone." if ok else "Couldn't send the screenshot.")

    def _send_image(self, image, cap=""):
        name, data = image
        self.island("thinking", text="Sending the screenshot to your phone")
        ok = self.send_phone_file(name, data, cap or "🖼 From your laptop", photo=len(data) < 10 * 1024 * 1024)
        self.sound("done" if ok else "fail")
        self.island("done" if ok else "fail", text="Sent to your phone." if ok else "Couldn't send it.")

    def _send_files(self, paths, cap=""):
        names = paths[0].name if len(paths) == 1 else f"{len(paths)} files"
        self.island("thinking", text=f"Sending {names} to your phone")
        failed = []
        for i, path in enumerate(paths):
            try:
                size = path.stat().st_size
            except OSError:
                failed.append(f"{path.name} (can't read it)")
                continue
            if size > 50 * 1024 * 1024:
                failed.append(f"{path.name} (over 50 MB)")
                continue
            photo = path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") and size < 10 * 1024 * 1024
            caption = cap if (cap and i == 0) else ("" if photo else f"📎 {path.name}")
            try:
                with path.open("rb") as fh:             # streamed, not read into memory (files up to 50 MB)
                    ok = self.send_phone_file(path.name, fh, caption, photo=photo)
            except OSError:
                ok = False
            if not ok:
                failed.append(path.name)
        ok = len(failed) < len(paths)
        self.sound("done" if not failed else "fail")
        if not failed:
            text = f"Sent {names} to your phone."
        elif ok:
            text = "Sent, except: " + ", ".join(failed)
        else:
            text = "Couldn't send " + ", ".join(failed)
        self.island("done" if not failed else "fail", text=text)

    def _compose(self, text=""):
        self.island("thinking", text="Type your message in the box")
        try:
            out = subprocess.run(["/usr/bin/python3", str(Path(__file__).resolve().parent / "compose.py"), "--text", text],
                                 capture_output=True, text=True, timeout=3600).stdout.strip()
            data = json.loads(out) if out else None
        except (OSError, subprocess.SubprocessError, ValueError):
            data = None
        if not data:
            self.island("done", text="Not sent.")
            return
        if data.get("text") and not self.send_phone(data["text"]):
            self.sound("fail")
            self.island("fail", text="Couldn't reach Telegram.")
            return
        paths = [Path(p) for p in data.get("files", []) if Path(p).is_file()]
        if paths:
            self._send_files(paths[:10])
            return
        self.sound("done")
        self.island("done", text="Message sent to your phone.")

    def send_phone_file(self, name, data, caption="", photo=False):
        if not (self.tg_token and self.tg_chat):
            return False
        method, field = ("sendPhoto", "photo") if photo else ("sendDocument", "document")
        if hasattr(data, "seek"):
            data.seek(0)                                # a retry as a document starts the file again
        try:
            r = httpx.post(f"https://api.telegram.org/bot{self.tg_token}/{method}",
                           data={"chat_id": self.tg_chat, "caption": caption[:1000]},
                           files={field: (name, data)}, timeout=120)
            if r.status_code != 200 and photo:          # Telegram refuses some images as photos
                return self.send_phone_file(name, data, caption, photo=False)
            return r.status_code == 200
        except httpx.HTTPError:
            return False

    # ------------------------------------------------------------------ from the phone (Island Files)
    def inbox(self, t, raw):
        if re.fullmatch(r"open (my |the )?(island files|phone files|files from (my )?phone|phone inbox|inbox)( folder)?", t):
            box = phonelink.inbox(self.cfg)
            box.mkdir(parents=True, exist_ok=True)
            run("xdg-open", str(box), wait=False)
            return "Opening Island Files."
        if re.fullmatch(r"what did i (get|receive|send) from (my )?phone|(show|read) (me )?(my )?(phone messages|messages "
                        r"from (my )?phone|island files)|anything (new )?from (my )?phone", t):
            items = phonelink.recent(6)
            if not items:
                return "Nothing from your phone yet."
            lines = []
            for it in items:
                when = it["time"][11:16]
                lines.append(f"{when}  {it.get('name') or it.get('text', '')}"[:90])
            self.island("answer", title="From your phone", text="\n".join(lines))
            return ASYNC
        m = re.fullmatch(r"(?P<verb>open|show|copy|paste) (the |my )?(last|latest|newest) (?P<what>thing|file|photo|picture|"
                         r"video|voice note|message|link|text|one) (from|i sent from|from my) (my )?phone", t)
        if m:
            kinds = {"photo": {"photo"}, "picture": {"photo"}, "video": {"video"}, "voice note": {"voice"},
                     "file": {"file", "photo", "video", "voice"}, "message": {"text", "link"}, "text": {"text", "link"},
                     "link": {"link"}}.get(m.group("what"))
            item = next((i for i in phonelink.recent(200) if not kinds or i["kind"] in kinds), None)
            if not item:
                raise Failed("Nothing like that from your phone yet.")
            if m.group("verb") in ("copy", "paste"):
                text = item.get("text") or item.get("path", "")
                self.clipboard.put(text)
                if m.group("verb") == "paste":
                    time.sleep(0.1)
                    key("ctrl+v")
                    return "Pasted."
                return "Copied."
            if "path" in item:
                if not Path(item["path"]).exists():
                    raise Failed(f"{item['name']} was moved or deleted.")
                run("xdg-open", item["path"], wait=False)
                return f"Opening {item['name']}."
            self.island("answer", title="From your phone", text=item.get("text", ""))
            return ASYNC
        return None

    @staticmethod
    def _browser_url():
        active = run("xdotool", "getactivewindow", "getwindowname").lower()
        if not any(b in active for b in ("brave", "chrome", "chromium", "firefox", "edge", "vivaldi", "opera")):
            return ""
        return commands.current_url()

    def _phone_or_fail(self, text):
        if not self.send_phone(text):
            raise Failed("Couldn't reach Telegram. Check TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.")

    def send_phone(self, text):
        if not (self.cfg.get("phone", {}).get("enabled", True) and self.tg_token and self.tg_chat):
            return False
        try:
            r = httpx.post(f"https://api.telegram.org/bot{self.tg_token}/sendMessage",
                           json={"chat_id": self.tg_chat, "text": text, "disable_web_page_preview": False},
                           timeout=10)
            return r.status_code == 200 and r.json().get("ok", False)
        except (httpx.HTTPError, ValueError):
            return False
