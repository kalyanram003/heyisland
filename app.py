#!/usr/bin/python3
"""The HeyIsland app: the tray icon and the HeyIsland window.

    app.py                 open the window (starts the tray icon too)
    app.py --hidden        tray icon only (used at login and whenever HeyIsland starts)
    app.py --page phone    open the window on a page: home, features, phone, ai, history, settings, about
    app.py --settings git  open the window on a settings page

Only one copy runs: starting it again just brings the window forward.
Closing the window keeps the tray icon; "Quit HeyIsland" in the tray menu stops everything.
"""
import copy
import re
import subprocess
import sys
import threading
import tomllib
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("XApp", "1.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, XApp  # noqa: E402

try:                       # Ubuntu's GNOME shows tray icons only through AppIndicator
    gi.require_version("AyatanaAppIndicator3", "0.1")
    from gi.repository import AyatanaAppIndicator3 as AppIndicator  # noqa: E402
except (ValueError, ImportError):
    AppIndicator = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalog  # noqa: E402
import connect  # noqa: E402
import control  # noqa: E402
import phonelink  # noqa: E402
import settings  # noqa: E402
from settings import MODEL_DEFAULTS  # noqa: E402

APP_ID = "io.github.kalyanram003.HeyIsland"
ICONS = settings.HERE / "icons"
REPO = "https://github.com/kalyanram003/heyisland"


def _version():
    """The one version number, from pyproject.toml."""
    try:
        return tomllib.loads((settings.HERE / "pyproject.toml").read_text())["project"]["version"]
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        return "dev"


VERSION = _version()

def mic_volume():
    out = subprocess.run(["pactl", "get-source-volume", "@DEFAULT_SOURCE@"], capture_output=True, text=True).stdout
    m = re.search(r"(\d+)%", out)
    return int(m.group(1)) if m else None


def chip(text):
    lab = label(text, "chip", halign=Gtk.Align.START)
    return lab


def flow():
    return Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=12, column_spacing=8,
                       row_spacing=8, homogeneous=False)


def label(text, *classes, xalign=0, wrap=False, **kw):
    lab = Gtk.Label(label=text, xalign=xalign, wrap=wrap, **kw)
    for c in classes:
        lab.get_style_context().add_class(c)
    return lab


def secret_entry(placeholder):
    e = Gtk.Entry(visibility=False, placeholder_text=placeholder, hexpand=True,
                  input_purpose=Gtk.InputPurpose.PASSWORD)
    e.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, "view-reveal-symbolic")
    e.set_icon_tooltip_text(Gtk.EntryIconPosition.SECONDARY, "Show or hide")
    e.connect("icon-press", lambda w, *_: w.set_visibility(not w.get_visibility()))
    return e


def link_button(text, url):
    b = Gtk.LinkButton(uri=url, label=text)
    return b


def card(*children, spacing=8):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    box.get_style_context().add_class("card")
    for c in children:
        box.pack_start(c, False, False, 0)
    return box


def page_box(title, subtitle=""):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin=26)
    box.pack_start(label(title, "h1"), False, False, 0)
    if subtitle:
        box.pack_start(label(subtitle, "muted", wrap=True), False, False, 0)
    scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
    scroll.add(box)
    return scroll, box


PAGES = [("home", "Home", "go-home-symbolic"),
         ("features", "Features", "view-grid-symbolic"),
         ("phone", "Phone", "phone-symbolic"),
         ("ai", "AI answers", "dialog-question-symbolic"),
         ("history", "History", "document-open-recent-symbolic"),
         ("settings", "Settings", "emblem-system-symbolic"),
         ("about", "About", "help-about-symbolic")]
ALIASES = {"connections": "ai", "groq": "ai", "commands": "features", "help": "about"}

# Status colours with enough contrast on both light and dark themes (picked at start-up).
COLORS = {"ok": "#1a7f37", "bad": "#cf222e", "off": "#57606a"}
DARK = {"ok": "#3fb950", "bad": "#ff7b72", "off": "#9aa3ad"}

CSS = """
.sidebar { background-color: alpha(@theme_fg_color, 0.035); }
.sidebar row { padding: 9px 14px; border-radius: 8px; margin: 1px 8px; }
.brand { font-size: 1.25em; font-weight: 800; }
.muted { opacity: 0.8; }
.small { font-size: 0.92em; }
.h1 { font-size: 1.6em; font-weight: 800; }
.h2 { font-size: 1.12em; font-weight: 700; }
.card { background-color: alpha(@theme_fg_color, 0.05); border-radius: 14px; padding: 18px; }
.chip { background-color: alpha(@theme_selected_bg_color, 0.16); border-radius: 999px; padding: 4px 12px; }
.badge { border-radius: 999px; padding: 2px 10px; font-size: 0.85em; font-weight: 700; }
.badge-offline { background-color: alpha(OK, 0.18); }
.badge-groq { background-color: alpha(#8250df, 0.22); }
.badge-phone { background-color: alpha(#0969da, 0.22); }
.ok { color: OK; }
.bad { color: BAD; }
.said { font-weight: 700; }
"""


def pick_colors():
    """Darker greens and reds on light themes, lighter ones on dark themes."""
    found, bg = Gtk.Window().get_style_context().lookup_color("theme_bg_color")
    if found and 0.299 * bg.red + 0.587 * bg.green + 0.114 * bg.blue < 0.5:     # a dark background
        COLORS.update(DARK)
    return CSS.replace("OK", COLORS["ok"]).replace("BAD", COLORS["bad"]).encode()


def coloured(ok, text):
    colour = COLORS["ok"] if ok is True else COLORS["bad"] if ok is False else COLORS["off"]
    return f"<span foreground='{colour}'>{GLib.markup_escape_text(text)}</span>"


def named(widget, name):
    """The name a screen reader says for a widget that has no visible label of its own."""
    widget.get_accessible().set_name(name)
    return widget


def button(text, action, primary=False, tip=None):
    b = Gtk.Button(label=text, halign=Gtk.Align.START)
    if primary:
        b.get_style_context().add_class("suggested-action")
    if tip:
        b.set_tooltip_text(tip)
    b.connect("clicked", lambda *_: action())
    return b


def row(*widgets, spacing=8):
    box = Gtk.Box(spacing=spacing)
    for w in widgets:
        box.pack_start(w, isinstance(w, Gtk.Entry), isinstance(w, Gtk.Entry), 0)
    return box


def badge(needs):
    title, tip = catalog.NEEDS[needs]
    b = label(title, "badge", f"badge-{needs}", valign=Gtk.Align.CENTER, tooltip_text=tip)
    return b


def expander(title, *children, expanded=False):
    exp = Gtk.Expander(label=title, expanded=expanded)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=8)
    for c in children:
        box.pack_start(c, False, False, 0)
    exp.add(box)
    return exp


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="HeyIsland", default_width=1000, default_height=700)
        self.app = app
        self.set_size_request(640, 480)
        self.set_icon_from_file(str(ICONS / "heyisland.svg"))
        self.connect("delete-event", lambda *_: self.hide_on_delete())
        self.connect("key-press-event", self.on_key)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, hexpand=True, vexpand=True)
        self.stack.add_named(self.home_page(), "home")
        self.stack.add_named(self.features_page(), "features")
        self.stack.add_named(self.phone_page(), "phone")
        self.stack.add_named(self.ai_page(), "ai")
        self.stack.add_named(self.history_page(), "history")
        import settings_ui
        self.settings_panel = settings_ui.SettingsPanel()
        self.stack.add_named(self.settings_panel, "settings")
        self.stack.add_named(self.about_page(), "about")

        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, width_request=210)
        side.get_style_context().add_class("sidebar")
        brand = Gtk.Box(spacing=10, margin=16)
        brand.pack_start(Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(str(ICONS / "heyisland.svg"), 40, 40)),
                         False, False, 0)
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        names.pack_start(label("HeyIsland", "brand"), False, False, 0)
        self.side_status = label("", "small")
        names.pack_start(self.side_status, False, False, 0)
        brand.pack_start(names, False, False, 0)
        side.pack_start(brand, False, False, 0)
        self.nav = named(Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE), "Pages")
        self.nav.get_style_context().add_class("sidebar")
        for i, (name, title, icon) in enumerate(PAGES, 1):
            r = Gtk.ListBoxRow(tooltip_text=f"Alt+{i}")
            r.page = name
            b = Gtk.Box(spacing=10)
            b.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU), False, False, 0)
            b.pack_start(label(title), False, False, 0)
            r.add(b)
            named(r, title)
            self.nav.add(r)
        self.nav.connect("row-selected", lambda _lb, r: r and self._open(r.page))
        side.pack_start(self.nav, True, True, 0)
        side.pack_end(label(f"Version {VERSION}", "small", "muted", margin=14), False, False, 0)

        body = Gtk.Box()
        body.pack_start(side, False, False, 0)
        body.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)
        body.pack_start(self.stack, True, True, 0)
        self.add(body)
        self.show_page("home")
        self.refresh()

    def _open(self, page):
        self.stack.set_visible_child_name(page)
        if page == "phone":
            self.fill_received()
        if page == "home":
            self.refresh()

    def show_page(self, name, sub=None):
        name = ALIASES.get(name, name)
        if name not in {p[0] for p in PAGES}:
            sub, name = name, "settings"            # a settings section, like "git" or "files"
        for r in self.nav.get_children():
            if r.page == name:
                self.nav.select_row(r)
        self._open(name)
        if name == "settings" and sub:
            self.settings_panel.show_page(sub)

    def on_key(self, _w, ev):
        ctrl = ev.state & Gdk.ModifierType.CONTROL_MASK
        alt = ev.state & Gdk.ModifierType.MOD1_MASK
        if ctrl and ev.keyval in (Gdk.KEY_f, Gdk.KEY_F):
            self.show_page("features")
            self.feature_search.grab_focus()
            return True
        if ctrl and ev.keyval in (Gdk.KEY_w, Gdk.KEY_W):
            self.hide()
            return True
        if alt and Gdk.KEY_1 <= ev.keyval <= Gdk.KEY_1 + len(PAGES) - 1:
            self.show_page(PAGES[ev.keyval - Gdk.KEY_1][0])
            return True
        return False

    # ------------------------------------------------------------------ home
    def home_page(self):
        scroll, box = page_box("Home")
        self.status_icon = Gtk.Image()
        self.status_title = label("", "h1")
        self.status_text = label("", "muted", wrap=True)
        self.switch = named(Gtk.Switch(valign=Gtk.Align.CENTER, tooltip_text="Turn HeyIsland on or off (Super+J)"),
                            "HeyIsland on or off")
        self.switch_handler = self.switch.connect("state-set", self.on_switch)
        top = Gtk.Box(spacing=16)
        top.pack_start(self.status_icon, False, False, 0)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER)
        texts.pack_start(self.status_title, False, False, 0)
        texts.pack_start(self.status_text, False, False, 0)
        top.pack_start(texts, True, True, 0)
        top.pack_end(self.switch, False, False, 0)
        box.pack_start(card(top), False, False, 0)

        # three things that make HeyIsland work well, each with its fix one click away
        self.checks = {}
        rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for key, title in (("mic", "Microphone"), ("ai", "AI answers (Groq)"), ("phone", "Phone (Telegram)")):
            mark = label("", "h2", valign=Gtk.Align.START, xalign=0.5, width_chars=2)
            detail = label("", "muted", "small", wrap=True)
            action = Gtk.Button(valign=Gtk.Align.CENTER)
            action.connect("clicked", lambda _b, k=key: self.fix(k))
            texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            texts.pack_start(label(title, "h2"), False, False, 0)
            texts.pack_start(detail, False, False, 0)
            r = Gtk.Box(spacing=12)
            r.pack_start(mark, False, False, 0)
            r.pack_start(texts, True, True, 0)
            r.pack_end(action, False, False, 0)
            rows.pack_start(r, False, False, 0)
            self.checks[key] = (mark, detail, action)
        self.checks_title = label("Get started", "h2")
        box.pack_start(card(self.checks_title, rows, spacing=12), False, False, 0)

        chips = flow()
        for s in catalog.TRY:
            chips.add(chip(f"hey, {s}"))
        box.pack_start(card(label("Try saying", "h2"), chips,
                            button("See all features", lambda: self.show_page("features"))), False, False, 0)

        self.recent = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(card(label("Recent", "h2"), self.recent,
                            button("All history", lambda: self.show_page("history"))), False, False, 0)
        return scroll

    def fix(self, key):
        if key == "mic":
            subprocess.run(["pactl", "set-source-volume", "@DEFAULT_SOURCE@", "35%"])
            self.refresh()
        else:
            self.show_page(key)

    def on_switch(self, _sw, state):
        if state != control.engine_running():
            control.start() if state else control.stop()
            control.beep(state)
            self.app.loading_until = GLib.get_monotonic_time() + 12_000_000 if state else 0
        GLib.timeout_add(300, self.app.refresh)
        return False

    # ------------------------------------------------------------------ features
    def features_page(self):
        scroll, box = page_box("Features", "Everything HeyIsland can do. Start with \"hey\" (\"hey island\" and "
                                           "\"hey jarvis\" work too), then say one of the examples, in your own words.")
        self.feature_search = named(Gtk.SearchEntry(placeholder_text="Search features, e.g. phone, port, screenshot  "
                                                                     "(Ctrl+F)"), "Search features")
        box.pack_start(self.feature_search, False, False, 0)
        legend = Gtk.Box(spacing=8)
        for needs in catalog.NEEDS:
            legend.pack_start(badge(needs), False, False, 0)
        legend.pack_start(label("Hover a badge to see what it means.", "small", "muted"), False, False, 0)
        box.pack_start(legend, False, False, 0)
        self.no_match = label("No feature matches. Try another word.", "muted")
        self.no_match.set_no_show_all(True)
        box.pack_start(self.no_match, False, False, 0)
        self.feature_cards = {}
        for f in catalog.FEATURES:
            head = Gtk.Box(spacing=10)
            head.pack_start(Gtk.Image.new_from_icon_name(f["icon"], Gtk.IconSize.LARGE_TOOLBAR), False, False, 0)
            head.pack_start(label(f["name"], "h2"), False, False, 0)
            head.pack_start(badge(f["needs"]), False, False, 0)
            examples = flow()
            for s in f["say"][:3]:
                examples.add(chip(f"hey, {s}"))
            parts = [head, label(f["what"], wrap=True), examples]
            if len(f["say"]) > 3:
                more = flow()
                for s in f["say"][3:]:
                    more.add(chip(f"hey, {s}"))
                parts.append(expander(f"More examples ({len(f['say']) - 3})", more))
            if f["setup"]:
                where = {"phone": "Phone setup", "ai": "AI answers setup"}.get(f["setup"], "Settings")
                parts.append(button(where, lambda s=f["setup"]: self.show_page(s),
                                    tip=f"Open the {where.lower()} for {f['name'].lower()}"))
            c = card(*parts)
            named(c, f["name"])
            self.feature_cards[f["id"]] = c
            box.pack_start(c, False, False, 0)

        def on_search(entry):
            hits = {f["id"] for f in catalog.search(entry.get_text())}
            for fid, c in self.feature_cards.items():
                c.set_visible(fid in hits)
            self.no_match.set_visible(not hits)
        self.feature_search.connect("search-changed", on_search)
        return scroll

    # ------------------------------------------------------------------ phone
    def phone_page(self):
        scroll, box = page_box("Phone", "Send things from this laptop to your phone, and receive what you send from "
                                        "your phone. It uses your own Telegram bot, so messages go only to you.")
        # ---- status: sending and receiving
        self.tg_status = label("", wrap=True)
        self.rx_switch = named(Gtk.Switch(valign=Gtk.Align.CENTER), "Receive from my phone")
        self.rx_switch.set_active(self.app.cfg().get("phone", {}).get("receive", False))
        self.rx_switch.connect("notify::active", lambda *_: self.rx_save())
        self.rx_status = label("", wrap=True)
        self.rx_folder = named(Gtk.Entry(text=self.app.cfg().get("phone", {}).get("inbox", "~/Island Files"),
                                         hexpand=True), "Island Files folder")
        send_head = Gtk.Box(spacing=12)
        send_head.pack_start(label("Send to your phone", "h2"), True, True, 0)
        rx_head = Gtk.Box(spacing=12)
        rx_head.pack_start(label("Receive from your phone", "h2"), True, True, 0)
        rx_head.pack_end(self.rx_switch, False, False, 0)
        box.pack_start(card(
            send_head, self.tg_status,
            label("Select files or text, then say \"hey, send this to my phone\". Or \"hey, send a message to my "
                  "phone\" to type one.", "muted", "small", wrap=True),
            Gtk.Separator(margin_top=6, margin_bottom=6),
            rx_head, self.rx_status,
            label("Send your bot text, links, photos, videos, voice notes or files. They're saved in this folder "
                  "(Photos, Videos, Voice, Files and Messages.md), text is copied and you get a pop-up. Only your own "
                  "chat is accepted. Works while the microphone is off.", "muted", "small", wrap=True),
            row(self.rx_folder, button("Save folder", self.rx_save), button("Open folder", self.app.open_inbox)),
            spacing=8), False, False, 0)

        # ---- recently received
        self.received_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(card(label("From your phone, recently", "h2"), self.received_box), False, False, 0)

        # ---- what to say
        chips = flow()
        for fid in ("tophone", "fromphone"):
            f = next(x for x in catalog.FEATURES if x["id"] == fid)
            for s in f["say"][:4]:
                chips.add(chip(f"hey, {s}"))
        box.pack_start(card(label("What you can say", "h2"), chips,
                            button("All features", lambda: self.show_page("features"))), False, False, 0)

        # ---- set up (folded away once it works)
        self.tg_token = named(secret_entry("123456789:AA...   (leave empty to keep the current token)"), "Bot token")
        self.tg_chat = named(Gtk.Entry(placeholder_text="your chat id, e.g. 123456789"), "Chat id")
        self.tg_result = label("", "small", wrap=True)
        self.tg_bot_name = ""
        self.open_bot = Gtk.Button(label="Open your bot", sensitive=False)
        self.open_bot.connect("clicked", lambda *_: Gtk.show_uri_on_window(self, f"https://t.me/{self.tg_bot_name}",
                                                                         Gdk.CURRENT_TIME))

        def step(n, text, *widgets):
            b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=4)
            b.pack_start(label(f"{n}.  {text}", wrap=True), False, False, 0)
            if widgets:
                r = row(*widgets)
                r.set_margin_start(22)
                b.pack_start(r, False, False, 0)
            return b

        self.setup_steps = expander(
            "Set up your phone",
            step(1, "In Telegram, open @BotFather, send /newbot, and pick a name and a username ending in \"bot\". "
                    "It replies with a token. Do this on the laptop (web.telegram.org) so you can paste it here.",
                 link_button("Open @BotFather", "https://t.me/BotFather")),
            step(2, "Paste the token and check it.", self.tg_token, button("Check token", self.tg_check)),
            step(3, "Open your bot, press Start or send it \"hi\", then find your chat.", self.open_bot,
                 button("Find my chat", self.tg_find)),
            step(4, "Your chat id (found for you, or type it: @userinfobot on Telegram shows it).", self.tg_chat),
            step(5, "Send a test message, then save.", button("Send a test message", self.tg_test)),
            row(button("Save", self.tg_save, primary=True), button("Remove saved phone", lambda: self.tg_save(remove=True))),
            self.tg_result)
        box.pack_start(card(self.setup_steps), False, False, 0)
        return scroll

    def fill_received(self):
        for c in self.received_box.get_children():
            c.destroy()
        items = phonelink.recent(6)
        if not items:
            self.received_box.pack_start(label("Nothing yet. Send your bot a photo or a message to try it.", "muted"),
                                         False, False, 0)
        icons = {"photo": "image-x-generic-symbolic", "video": "video-x-generic-symbolic",
                 "voice": "audio-x-generic-symbolic", "file": "text-x-generic-symbolic",
                 "link": "web-browser-symbolic", "text": "mail-unread-symbolic"}
        for it in items:
            r = Gtk.Box(spacing=12)
            r.pack_start(label(it["time"][11:16], "muted", "small"), False, False, 0)
            r.pack_start(Gtk.Image.new_from_icon_name(icons.get(it["kind"], "text-x-generic-symbolic"),
                                                      Gtk.IconSize.MENU), False, False, 0)
            text = it.get("name") or it.get("text", "")
            r.pack_start(label(text[:90] + ("…" if len(text) > 90 else ""), ellipsize=3), True, True, 0)
            if it.get("path"):
                r.pack_end(button("Open", lambda p=it["path"]: subprocess.Popen(["xdg-open", p])), False, False, 0)
            else:
                r.pack_end(button("Copy", lambda t=text: self.app.copy_text(t)), False, False, 0)
            self.received_box.pack_start(r, False, False, 0)
        self.received_box.show_all()

    # ------------------------------------------------------------------ AI answers (Groq)
    def ai_page(self):
        scroll, box = page_box("AI answers", "Questions, web search, screen and page questions, selected-text actions "
                                             "and the git helper use Groq. Everything else works without it.")
        self.groq_status = label("", wrap=True)
        self.groq_entry = named(secret_entry("gsk_...   (leave empty to keep the current key)"), "Groq API key")
        self.groq_result = label("", "small", wrap=True)
        box.pack_start(card(
            label("Groq key", "h2"),
            label("The free plan is enough for daily use. With a paid plan, paste that key here and choose bigger "
                  "models below. Keys are saved only on this computer and only sent to Groq.", "muted", wrap=True),
            self.groq_status, self.groq_entry,
            row(button("Test", self.groq_test, tip="Check the key and list its models"),
                button("Save key", self.groq_save, primary=True),
                button("Remove saved key", lambda: self.groq_save(remove=True)),
                link_button("Get a free key", "https://console.groq.com/keys")),
            self.groq_result), False, False, 0)

        self.model_boxes = {}
        grid = Gtk.Grid(column_spacing=14, row_spacing=6)
        rows = [("answers", "Answers", "Normal questions and selected-text actions"),
                ("answers_backup", "Answers backup", "Used if the first model fails or hits its limit"),
                ("web_search", "Web search", "Live questions. Needs Groq's browser search: the gpt-oss models"),
                ("web_search_backup", "Web search backup", ""),
                ("vision", "Screen", "\"What's on my screen\". Needs a model that reads images")]
        for r, (k, title, note) in enumerate(rows):
            combo = Gtk.ComboBoxText.new_with_entry()
            combo.set_hexpand(True)
            named(combo, f"{title} model")
            named(combo.get_child(), f"{title} model")
            self.model_boxes[k] = combo
            lab = label(title, xalign=1)
            lab.set_mnemonic_widget(combo)
            grid.attach(lab, 0, r * 2, 1, 1)
            grid.attach(combo, 1, r * 2, 1, 1)
            if note:
                grid.attach(label(note, "small", "muted"), 1, r * 2 + 1, 1, 1)
        self.models_result = label("", "small", wrap=True)
        box.pack_start(card(expander(
            "Advanced: choose models",
            label("Press Test above to list every model your key can use.", "muted", wrap=True), grid,
            row(button("Save models", self.models_save, primary=True),
                button("Free-plan defaults", lambda: self.models_fill(defaults=True)),
                link_button("All Groq models", "https://console.groq.com/docs/models")),
            self.models_result)), False, False, 0)
        self.models_fill()
        self.connections_refresh()
        return scroll

    def connections_refresh(self):
        cfg = self.app.cfg()
        rx = self.app.receiver
        state = {"receiving": True, "off": None}.get(rx.state, False)
        self.rx_status.set_markup(coloured(state, ("● " if state else "✗ " if state is False else "○ ") + rx.text))
        for name, lab in (("GROQ_API_KEY", self.groq_status), ("TELEGRAM_BOT_TOKEN", self.tg_status)):
            value, src = settings.secret(name, cfg), settings.secret_source(name, cfg)
            if value:
                where = {"environment": "an environment variable", "secrets.env": "secrets.env"}.get(src, src)
                extra = ""
                if name == "TELEGRAM_BOT_TOKEN":
                    chat = settings.secret("TELEGRAM_CHAT_ID", cfg) or settings.secret("TELEGRAM_HOME_CHANNEL", cfg)
                    extra = "  ·  chat set" if chat else "  ·  no chat id yet"
                what = "bot token" if name == "TELEGRAM_BOT_TOKEN" else "key"
                lab.set_markup(coloured(True, "✓ Connected") + f"  ·  {what} …{GLib.markup_escape_text(value[-4:])} "
                               f"from {GLib.markup_escape_text(str(where))}{extra}")
            else:
                lab.set_markup(coloured(False, "✗ Not set up yet"))
        phone_ok = bool(settings.secret("TELEGRAM_BOT_TOKEN", cfg) and
                        (settings.secret("TELEGRAM_CHAT_ID", cfg) or settings.secret("TELEGRAM_HOME_CHANNEL", cfg)))
        self.setup_steps.set_label("Change the bot or set it up again" if phone_ok else "Set up your phone (5 steps)")
        if not phone_ok:
            self.setup_steps.set_expanded(True)
        if not self.tg_chat.get_text():
            self.tg_chat.set_text(settings.secret("TELEGRAM_CHAT_ID", cfg) or settings.secret("TELEGRAM_HOME_CHANNEL", cfg) or "")

    # ------------------------------------------------------------------ history
    def history_page(self):
        scroll, box = page_box("History", "What HeyIsland did since it last started. Speech without \"hey\" is never "
                                          "logged. The log stays on this computer.")
        self.history_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.pack_start(self.history_list, False, False, 0)
        log = Gtk.Button(label="Open the log file", halign=Gtk.Align.START)
        log.connect("clicked", lambda *_: subprocess.Popen(["xdg-open", str(settings.LOG)]))
        box.pack_start(log, False, False, 0)
        return scroll

    def history_row(self, h, compact=False):
        icon = {"done": "emblem-ok-symbolic", "answer": "dialog-information-symbolic", "fail": "dialog-warning-symbolic",
                "background": "content-loading-symbolic"}.get(h["kind"], "content-loading-symbolic")
        row = Gtk.Box(spacing=12)
        row.pack_start(label(h["time"][:5], "muted", "small", valign=Gtk.Align.START), False, False, 0)
        row.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU), False, False, 0)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        texts.pack_start(label(f"“{h['cmd']}”", "said", wrap=True), False, False, 0)
        result = h["result"] or "…"
        if compact and len(result) > 140:
            result = result[:139] + "…"
        lab = label(result, "muted", "bad" if h["kind"] == "fail" else "muted", wrap=True, selectable=not compact)
        texts.pack_start(lab, False, False, 0)
        row.pack_start(texts, True, True, 0)
        return row

    def fill_history(self, items):
        key = repr(items[:50])
        if getattr(self, "_history_key", None) == key:
            return
        self._history_key = key
        for box, rows, compact in ((self.history_list, items[:50], False), (self.recent, items[:4], True)):
            for c in box.get_children():
                c.destroy()
            if not rows:
                box.pack_start(label("Nothing yet. Try \"hey, what time is it\".", "muted"), False, False, 0)
            for h in rows:
                box.pack_start(card(self.history_row(h, compact)) if not compact else self.history_row(h, True),
                               False, False, 0)
            box.show_all()

    def _key(self, entry, name):
        return entry.get_text().strip() or settings.secret(name, self.app.cfg()) or ""

    @staticmethod
    def _say(lab, ok, text):
        lab.set_markup(coloured(bool(ok), text))

    def _bg(self, lab, fn, args, done=None):
        lab.set_text("Checking…")

        def work():
            result = fn(*args)
            GLib.idle_add(lambda: (self._say(lab, result[0], result[1]), done and done(result)) and False)
        threading.Thread(target=work, daemon=True).start()

    # ---- Groq actions
    def groq_test(self):
        self._bg(self.groq_result, connect.groq_check, (self._key(self.groq_entry, "GROQ_API_KEY"),),
                 lambda r: r[0] and self.models_fill(available=r[2]))

    def groq_save(self, remove=False):
        key = self.groq_entry.get_text().strip()
        if remove:
            settings.set_secret("GROQ_API_KEY", "")
            self._say(self.groq_result, True, "Removed from secrets.env." + (
                " A key in another file is still used." if settings.secret("GROQ_API_KEY", self.app.cfg()) else ""))
            self.connections_refresh()
            return
        if not key:
            self._say(self.groq_result, False, "Paste a key first.")
            return

        def saved(r):
            if r[0]:
                settings.set_secret("GROQ_API_KEY", key)
                self.groq_entry.set_text("")
                self._say(self.groq_result, True, "Saved. HeyIsland uses it from your next command.")
                self.models_fill(available=r[2])
                self.connections_refresh()
                self.refresh()
        self._bg(self.groq_result, connect.groq_check, (key,), saved)

    # ---- models
    def models_fill(self, available=None, defaults=False):
        current = {**MODEL_DEFAULTS, **(self.app.cfg().get("models", {}) if not defaults else {})}
        if available is not None:
            self._available = available
        names = getattr(self, "_available", None) or sorted(set(MODEL_DEFAULTS.values()))
        for k, combo in self.model_boxes.items():
            combo.remove_all()
            for n in names:
                combo.append_text(n)
            combo.get_child().set_text(current.get(k, ""))
        if defaults:
            self.models_result.set_text("Free-plan defaults filled in. Press Save models to use them.")

    def models_save(self):
        chosen = {k: c.get_child().get_text().strip() for k, c in self.model_boxes.items()}
        if not all(chosen.values()):
            self._say(self.models_result, False, "Every model needs a name.")
            return
        known = getattr(self, "_available", None)
        unknown = [m for m in set(chosen.values()) if known and m not in known]
        cfg = self.app.cfg()
        cfg["models"] = chosen
        try:
            settings.save_config(cfg)
        except (ValueError, TypeError, OSError) as e:
            self._say(self.models_result, False, str(e))
            return
        self._say(self.models_result, not unknown, "Saved." + (f" Your key doesn't list: {', '.join(unknown)}."
                                                               if unknown else " HeyIsland uses them from your next command."))

    # ---- receiving
    def rx_save(self):
        if self.rx_switch.get_active() and self.tg_token.get_text().strip():
            self.tg_save()                        # a pasted but unsaved bot token: save it first
        cfg = self.app.cfg()
        phone = cfg.setdefault("phone", {})
        phone["receive"] = self.rx_switch.get_active()
        phone["inbox"] = self.rx_folder.get_text().strip() or "~/Island Files"
        try:
            settings.save_config(cfg)
        except (ValueError, TypeError, OSError) as e:
            self._say(self.tg_result, False, str(e))
            return
        self.app.restart_receiver()
        self.connections_refresh()

    # ---- Telegram actions
    def tg_check(self):
        def done(r):
            self.tg_bot_name = r[2]
            self.open_bot.set_sensitive(bool(r[0]))
            if r[0] and self.tg_token.get_text().strip():
                self._say(self.tg_result, True, r[1] + " Not saved yet: do steps 3 to 5 and press Save.")
        self._bg(self.tg_result, connect.telegram_bot, (self._key(self.tg_token, "TELEGRAM_BOT_TOKEN"),), done)

    def tg_find(self):
        self._bg(self.tg_result, connect.telegram_find_chat, (self._key(self.tg_token, "TELEGRAM_BOT_TOKEN"),),
                 lambda r: r[0] and self.tg_chat.set_text(r[2]))

    def tg_test(self):
        def done(r):
            if r[0] and self.tg_token.get_text().strip():
                self._say(self.tg_result, True, r[1] + " Now press Save to keep this bot.")
        self._bg(self.tg_result, connect.telegram_send,
                 (self._key(self.tg_token, "TELEGRAM_BOT_TOKEN"), self.tg_chat.get_text(),
                  "✅ HeyIsland is connected. \"Hey, send this to my phone\" will arrive here."), done)

    def tg_save(self, remove=False):
        if remove:
            settings.set_secret("TELEGRAM_BOT_TOKEN", "")
            settings.set_secret("TELEGRAM_CHAT_ID", "")
            self.tg_chat.set_text("")
            self._say(self.tg_result, True, "Removed from secrets.env.")
            self.connections_refresh()
            return
        token, chat = self.tg_token.get_text().strip(), self.tg_chat.get_text().strip()
        if not (token or settings.secret("TELEGRAM_BOT_TOKEN", self.app.cfg())):
            self._say(self.tg_result, False, "Paste the bot token first (step 2).")
            return
        if not re.fullmatch(r"-?\d{3,20}", chat):
            self._say(self.tg_result, False, "The chat id is a number. Use Find my chat (step 3).")
            return
        try:
            if token:
                settings.set_secret("TELEGRAM_BOT_TOKEN", token)
            settings.set_secret("TELEGRAM_CHAT_ID", chat)
        except ValueError as e:
            self._say(self.tg_result, False, str(e))
            return
        self.tg_token.set_text("")
        source = settings.secret_source("TELEGRAM_BOT_TOKEN", self.app.cfg())
        if not token and source not in ("secrets.env", "environment"):
            self._say(self.tg_result, False, f"Saved the chat id only: the token box was empty, so the bot is still the "
                                             f"one from {source}. Paste your new bot's token in step 2 and Save again.")
        else:
            self._say(self.tg_result, True, "Saved. \"Hey, send this to my phone\" works from your next command.")
        self.connections_refresh()
        self.refresh()

    # ------------------------------------------------------------------ about
    def about_page(self):
        scroll, box = page_box("About")
        head = Gtk.Box(spacing=18)
        head.pack_start(Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(str(ICONS / "heyisland.svg"), 96, 96)),
                        False, False, 0)
        t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER)
        t.pack_start(label("HeyIsland", "h1"), False, False, 0)
        t.pack_start(label(f"Version {VERSION}  ·  MIT license", "muted"), False, False, 0)
        t.pack_start(label("A private voice assistant for the Linux desktop. Say \"hey…\" and the answer grows out "
                           "of your taskbar clock.", wrap=True), False, False, 0)
        head.pack_start(t, True, True, 0)
        box.pack_start(head, False, False, 0)
        privacy = ("Your voice never leaves this computer: listening and speech-to-text run here, and anything you say "
                   "without \"hey\" is dropped. Questions go to Groq. Your screen, the open page, a git diff or selected "
                   "text are sent only when you ask about them. Things for your phone go through your own Telegram bot. "
                   "Clipboard history and file searches stay in memory.")
        box.pack_start(card(label("Privacy", "h2"), label(privacy, wrap=True)), False, False, 0)
        keys = Gtk.Grid(column_spacing=24, row_spacing=6)
        for r, (k, what) in enumerate((("Super+J", "Turn HeyIsland on or off, from anywhere"),
                                       ("Alt+1 … Alt+7", "Go to a page of this window"),
                                       ("Ctrl+F", "Search features"),
                                       ("Ctrl+W", "Close this window (HeyIsland keeps running)"),
                                       ("Tab, arrows, Space", "Move around and press buttons without a mouse"))):
            keys.attach(label(k, "said"), 0, r, 1, 1)
            keys.attach(label(what, "muted"), 1, r, 1, 1)
        box.pack_start(card(label("Keyboard", "h2"), keys), False, False, 0)
        box.pack_start(card(label("Licenses", "h2"), label(
            "HeyIsland is MIT licensed. The speech models are downloaded when you install it and keep their own "
            "licenses. The wake word model (openWakeWord's \"hey jarvis\") is CC BY-NC-SA 4.0: free for personal "
            "use, not for commercial use.", "muted", wrap=True)), False, False, 0)
        box.pack_start(row(
            button("GitHub", lambda: Gtk.show_uri_on_window(self, REPO, Gdk.CURRENT_TIME)),
            button("Report a bug", lambda: Gtk.show_uri_on_window(self, REPO + "/issues/new/choose", Gdk.CURRENT_TIME)),
            button("Open the settings folder", lambda: subprocess.Popen(["xdg-open", str(settings.CONF_DIR)])),
            button("Open the log", lambda: subprocess.Popen(["xdg-open", str(settings.LOG)]))), False, False, 0)
        return scroll

    # ------------------------------------------------------------------ refresh
    def refresh(self):
        state = self.app.state()
        on = state != "off"
        titles = {"on": "Listening", "starting": "Starting…", "off": "Off"}
        texts = {"on": "Say \"hey, …\". Super+J or the switch turns it off.",
                 "starting": "Loading the speech models, a few seconds.",
                 "off": "The microphone is closed and its memory is freed. Turn it on with the switch or Super+J."}
        self.status_title.set_text(titles[state])
        self.status_text.set_text(texts[state])
        icon = "heyisland.svg" if on else "heyisland-off.svg"
        self.status_icon.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(str(ICONS / icon), 64, 64))
        self.side_status.set_markup(coloured(True if on else None, "●") + f" {titles[state]}")
        self.switch.handler_block(self.switch_handler)
        self.switch.set_active(on)
        self.switch.set_state(on)
        self.switch.handler_unblock(self.switch_handler)

        if self.stack.get_visible_child_name() == "home":          # pactl only when Home is showing
            cfg = self.app.cfg()
            vol = mic_volume()
            good = vol is not None and 25 <= vol <= 50
            mic = ("No microphone found. Plug one in or pick it in Sound settings." if vol is None else
                   f"Input level {vol}%: good." if good else
                   f"Input level {vol}%: too {'loud' if vol > 50 else 'quiet'}. 30–40% works best.")
            has_ai = bool(settings.secret("GROQ_API_KEY", cfg))
            has_phone = bool(settings.secret("TELEGRAM_BOT_TOKEN", cfg))
            states = {
                "mic": (good, mic, "Set to 35%", vol is not None and not good),
                "ai": (has_ai, "Connected. Questions, search, screen and pages work." if has_ai else
                       "Optional. Connect a free key to ask questions and read your screen and pages.",
                       "Manage" if has_ai else "Set up", True),
                "phone": (has_phone, "Connected. Send things to your phone and receive from it." if has_phone else
                          "Optional. Send photos, files and messages to your phone.",
                          "Manage" if has_phone else "Set up", True),
            }
            for key, (ok, text, action, show) in states.items():
                mark, detail, btn = self.checks[key]
                mark.set_markup(coloured(ok, "✓" if ok else "!"))
                named(mark, "Done" if ok else "Needs attention")
                detail.set_text(text)
                btn.set_label(action)
                btn.set_visible(show)
                btn.get_style_context().remove_class("suggested-action")
                if not ok and key != "phone":
                    btn.get_style_context().add_class("suggested-action")
            self.checks_title.set_text("All set" if all(s[0] for s in states.values()) else "Get started")
        try:
            st = settings.LOG.stat()
            stamp = (st.st_mtime_ns, st.st_size)
            if stamp != getattr(self, "_log_stamp", None):    # read the log again only when it changed
                self._log_stamp = stamp
                self.fill_history(control.parse_history(settings.LOG.read_text(errors="ignore")))
        except OSError:
            self.fill_history([])


class Tray:
    """The tray icon, on whichever kind of tray this desktop has.

    Cinnamon, XFCE and MATE on X11: XApp's icon (left click turns HeyIsland on or off).
    Ubuntu's GNOME and other StatusNotifier panels (KDE, Wayland): an AppIndicator (menu only).
    Neither: no icon (the window still opens from the app menu). Both would fall back to the old GtkStatusIcon, which shows nothing on
    Wayland and prints "gtk_widget_get_scale_factor: assertion failed" on every update.
    """

    def __init__(self, menu, toggle):
        self.kind, self.icon, self.shown = None, None, None
        x11 = type(Gdk.Display.get_default()).__name__ == "X11Display"
        if x11 and XApp.StatusIcon.any_monitors():
            self.kind, self.icon = "xapp", XApp.StatusIcon()
            self.icon.set_name("heyisland")
            self.icon.connect("activate", lambda _i, button, _t: button == 1 and toggle())
            self.icon.set_secondary_menu(menu)
        elif AppIndicator and self._notifier_host():
            self.kind = "indicator"
            self.icon = AppIndicator.Indicator.new("heyisland", str(ICONS / "heyisland-on.svg"),
                                                   AppIndicator.IndicatorCategory.APPLICATION_STATUS)
            self.icon.set_title("HeyIsland")
            self.icon.set_menu(menu)
            self.icon.set_status(AppIndicator.IndicatorStatus.ACTIVE)

    @staticmethod
    def _notifier_host():
        """Is a StatusNotifier panel running (Ubuntu's AppIndicator extension, KDE, waybar ...)?"""
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION)
            owner = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                                  "NameHasOwner", GLib.Variant("(s)", ("org.kde.StatusNotifierWatcher",)),
                                  GLib.VariantType("(b)"), Gio.DBusCallFlags.NONE, 2000, None)
            return owner.unpack()[0]
        except GLib.Error:
            return False

    def show(self, icon, tooltip):
        if (icon, tooltip) == self.shown:         # only when something changed
            return
        self.shown = (icon, tooltip)
        if self.kind == "xapp":
            self.icon.set_icon_name(str(icon))
            self.icon.set_tooltip_text(tooltip)
            self.icon.set_label("")
        elif self.kind == "indicator":
            self.icon.set_icon_full(str(icon), tooltip.split("\n")[0])


class HeyIslandApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window = None
        self.icon = None
        self.loading_until = 0
        self.receiver = phonelink.Receiver(on_item=lambda item: GLib.idle_add(self.on_received, item),
                                           on_state=lambda *_: GLib.idle_add(self.on_receiver_state),
                                           copy=self.copy_text)
        self._watched = None

    # ------------------------------------------------------------------ state
    def state(self):
        if control.engine_running():
            self.loading_until = 0
            return "on"
        if GLib.get_monotonic_time() < self.loading_until:
            return "starting"
        return "off"

    _cfg_cache = (None, {})

    @classmethod
    def cfg(cls):
        """The settings, read again only when config.toml changes (the window refreshes every 2 s)."""
        try:
            stamp = settings.CONFIG.stat().st_mtime_ns
        except OSError:
            stamp = None
        if stamp is None or stamp != cls._cfg_cache[0]:
            try:
                cls._cfg_cache = (stamp, settings.load_config())
            except Exception:
                return {}
        return copy.deepcopy(cls._cfg_cache[1])         # callers may change it before saving

    # ------------------------------------------------------------------ lifecycle
    def do_startup(self):
        Gtk.Application.do_startup(self)
        css = Gtk.CssProvider()
        css.load_from_data(pick_colors())
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.hold()                                  # keep running with only the tray icon
        self.make_tray()
        if settings.enabled() and not control.engine_running():
            control.start()
            self.loading_until = GLib.get_monotonic_time() + 12_000_000
        self.restart_receiver()
        GLib.timeout_add_seconds(2, self.refresh)

    def do_command_line(self, cmd):
        args = cmd.get_arguments()[1:]
        welcomed = settings.CONF_DIR / "welcomed"
        if not welcomed.exists() and not settings.secret("GROQ_API_KEY", self.cfg()):
            welcomed.parent.mkdir(parents=True, exist_ok=True)
            welcomed.touch()                         # first run without keys: show the setup once
            self.show_window("home")                  # the Get started list is on Home
            return 0
        if "--hidden" in args:
            self.refresh()
            return 0
        page, sub = "home", None
        if "--page" in args and args.index("--page") + 1 < len(args):
            page = args[args.index("--page") + 1]
        if "--settings" in args:
            page = "settings"
            i = args.index("--settings") + 1
            sub = args[i] if i < len(args) else None
        self.show_window(page, sub)
        return 0

    def show_window(self, page="home", sub=None):
        if not self.window:
            self.window = Window(self)
            self.window.show_all()
        self.window.show_page(page, sub)
        self.window.present()
        self.window.refresh()

    # ------------------------------------------------------------------ tray
    def make_tray(self):
        menu = Gtk.Menu()
        self.toggle_item = Gtk.MenuItem(label="Turn HeyIsland off")
        self.toggle_item.connect("activate", lambda *_: self.toggle())
        items = [("Open HeyIsland", lambda *_: self.show_window("home")), None,
                 (self.toggle_item, None), None,
                 ("Features", lambda *_: self.show_window("features")),
                 ("Phone", lambda *_: self.show_window("phone")),
                 ("Island Files", lambda *_: self.open_inbox()),
                 ("History", lambda *_: self.show_window("history")),
                 ("Settings", lambda *_: self.show_window("settings")), None,
                 ("Quit HeyIsland", lambda *_: self.quit_all())]
        for it in items:
            if it is None:
                menu.append(Gtk.SeparatorMenuItem())
                continue
            text, act = it
            mi = text if isinstance(text, Gtk.MenuItem) else Gtk.MenuItem(label=text)
            if act:
                mi.connect("activate", act)
            menu.append(mi)
        menu.show_all()
        self.icon = Tray(menu, self.toggle)
        self.refresh()

    def toggle(self):
        on = control.toggle()
        control.beep(on)
        self.loading_until = GLib.get_monotonic_time() + 12_000_000 if on else 0
        self.refresh()

    def quit_all(self):
        self.receiver.stop()
        was_on = settings.enabled()
        control.stop()
        settings.set_enabled(was_on)                 # quitting isn't "turn off": it comes back as it was at login
        self.release()
        self.quit()

    # ------------------------------------------------------------------ phone -> laptop
    def restart_receiver(self):
        cfg = self.cfg()
        self._watched = self._settings_times()
        self._wanted = phonelink.Receiver.wanted(cfg)
        self.receiver.start(cfg)

    @staticmethod
    def _settings_times():
        out = []
        for f in (settings.CONFIG, settings.SECRETS):
            try:
                out.append(f.stat().st_mtime)
            except OSError:
                out.append(0)
        return tuple(out)

    @staticmethod
    def copy_text(text):
        try:
            subprocess.run(["xclip", "-selection", "clipboard"], input=text.encode(), timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass

    def open_inbox(self):
        box = phonelink.inbox(self.cfg())
        box.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(["xdg-open", str(box)])

    def on_received(self, item):
        if self.window:
            self.window.fill_received()
        what = {"photo": "Photo", "video": "Video", "voice": "Voice note", "file": "File", "link": "Link",
                "text": "Message"}.get(item["kind"], "Something")
        body = item.get("name") or item.get("text", "")
        extra = "  (copied)" if item["kind"] in ("text", "link") else ""
        subprocess.Popen(["notify-send", "-i", str(ICONS / "heyisland.svg"), "-a", "HeyIsland",
                          f"📱 {what} from your phone", (body[:200] + extra).strip()])
        try:                                      # also in the island, if HeyIsland is on
            import json
            import socket
            s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            s.sendto(json.dumps({"state": "answer", "title": f"From your phone  ·  {what}",
                                 "text": body[:600] + extra}).encode(), settings.SOCK)
        except OSError:
            pass
        return False

    def on_receiver_state(self):
        if self.window:
            self.window.connections_refresh()
        return False

    def refresh(self):
        if self._settings_times() != self._watched:      # settings or keys changed: follow them
            self._watched = self._settings_times()
            if phonelink.Receiver.wanted(self.cfg()) != getattr(self, "_wanted", None):
                self.restart_receiver()
        state = self.state()
        on = state != "off"
        self.icon.show(ICONS / ("heyisland-on.svg" if on else "heyisland-off.svg"),
                       {"on": "HeyIsland: listening for \"hey…\"\nClick to turn off",
                        "starting": "HeyIsland: starting…",
                        "off": "HeyIsland: off (microphone closed)\nClick to turn on"}[state])
        self.toggle_item.set_label("Turn HeyIsland off" if on else "Turn HeyIsland on")
        if self.window and self.window.get_visible():
            self.window.refresh()
        return True


if __name__ == "__main__":
    GLib.set_prgname("heyisland")
    GLib.set_application_name("HeyIsland")
    sys.exit(HeyIslandApp().run(sys.argv))
