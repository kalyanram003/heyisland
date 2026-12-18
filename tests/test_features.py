from datetime import datetime as _dt
import json
import time
import tomllib

import pytest

import features as F


@pytest.fixture
def feat(calls, monkeypatch, tmp_path):
    monkeypatch.setattr(F, "REMINDERS", tmp_path / "reminders.json")
    monkeypatch.setattr(F, "NOTES", tmp_path / "notes.md")
    monkeypatch.setattr(F.Features, "_reminder_loop", lambda self: None)
    monkeypatch.setattr(F.clipboard.ClipboardHistory, "start", lambda self: None)
    monkeypatch.setattr(F.Features, "_selected_text", staticmethod(lambda: "some selected text"))
    started = []

    class FakeThread:
        def __init__(self, target, args=(), daemon=True):
            started.append((target.__name__, args))

        def start(self):
            pass

    monkeypatch.setattr(F.threading, "Thread", FakeThread)
    f = F.Features(lambda *a, **k: None, lambda kind: None)
    f.started = started
    f.sent = []
    monkeypatch.setattr(f, "send_phone", lambda text: f.sent.append(text) or True)
    return f


def test_routine_runs_configured_steps(feat, calls):
    reply = feat.handle("work mode", "KEY")
    assert reply.startswith("Work mode:")
    assert any(c[0] == "pactl" for c in calls)


@pytest.mark.parametrize("said, kind", [
    ("explain this error", "explain"),
    ("summarize this", "summary"),
    ("fix the grammar", "grammar"),
    ("make this shorter", "shorter"),
    ("translate this to spanish", "translate"),
    ("reply to this", "reply"),
])
def test_selection_actions_run_in_background(feat, said, kind):
    assert feat.handle(said, "KEY") is F.ASYNC
    assert feat.started[-1] == ("_selection_job", (kind, feat.started[-1][1][1], "some selected text"))


def test_selection_needs_a_key(feat):
    with pytest.raises(F.Failed):
        feat.handle("explain this", None)


def test_relative_reminder(feat):
    before = time.time()
    reply = feat.handle("remind me in 10 minutes to check the build", "KEY")
    assert reply.endswith("check the build")
    (item,) = feat._load()
    assert 590 <= item["at"] - before <= 610


@pytest.mark.parametrize("words, value", [("5", 5), ("five", 5), ("an", 1), ("two and a half", 2.5)])
def test_number_words(words, value):
    assert F.Features._number(words) == value


def test_clock_time_is_in_the_future():
    assert F.Features._clock("5:30 pm") > time.time()


@pytest.mark.parametrize("phrase, expected_dt, expected_what", [
    ("remind me tomorrow at 9 to call the bank", _dt(2026, 5, 13, 9, 0), "call the bank"),
    ("remind me at noon to eat", _dt(2026, 5, 12, 12, 0), "eat"),
    ("remind me in an hour and a half", _dt(2026, 5, 12, 11, 30), "Timer"),
    ("remind me on Friday at 6 pm to call mom", _dt(2026, 5, 15, 18, 0), "call mom"),
    ("set a timer for 1 minute 30 seconds", _dt(2026, 5, 12, 10, 1, 30), "Timer"),
])
def test_reminder_phrases(feat, monkeypatch, phrase, expected_dt, expected_what):
    frozen_now = _dt(2026, 5, 12, 10, 0, 0)  # Tuesday 10:00 AM

    class _FrozenDateTime(_dt):
        @classmethod
        def now(cls, tz=None):
            return frozen_now

    monkeypatch.setattr(F, "datetime", _FrozenDateTime)
    monkeypatch.setattr(F.time, "time", frozen_now.timestamp)

    reply = feat.handle(phrase, "KEY")
    assert reply is not None
    assert reply.endswith(expected_what)
    (item,) = feat._load()
    assert item["what"] == expected_what
    assert item["at"] == pytest.approx(expected_dt.timestamp())


def test_notes_round_trip(feat):
    assert feat.handle("note: ask about the deadline", "KEY") == "Noted."
    assert "ask about the deadline" in F.NOTES.read_text()


def test_send_spoken_text_to_phone(feat):
    assert feat.handle("send buy milk to my phone", "KEY") == "Sent to your phone: buy milk"
    assert feat.sent == ["buy milk"]


@pytest.mark.parametrize("out, code, summary", [
    ("Tests run: 42, Failures: 2, Errors: 1, Skipped: 3\nBUILD FAILURE", 1, "36 passed, 3 failed, 3 skipped"),
    ("BUILD SUCCESSFUL in 12s", 0, "build successful"),
    ("error: cannot find symbol", 1, "failed: error: cannot find symbol"),
])
def test_build_summaries(out, code, summary):
    assert F.Features._summarise(out, code) == summary


def test_dev_commands_only_run_when_listed(feat):
    assert feat.handle("rm -rf everything", "KEY") is None


def test_settings_saved_elsewhere_are_picked_up(feat, monkeypatch, tmp_path):
    conf = tmp_path / "config.toml"
    conf.write_text('[sites]\nmysite = "https://example.org"\n')
    monkeypatch.setattr(F, "CONFIG", conf)
    monkeypatch.setattr(F.settings, "load_config", lambda: tomllib.loads(conf.read_text()))
    feat.handle("what time is it", "KEY")
    assert F.commands.SITES["mysite"] == "https://example.org"
    conf.write_text('[sites]\nmysite = "https://example.net"\n')
    import os
    os.utime(conf, (1, 1))
    feat.handle("what time is it", "KEY")
    assert F.commands.SITES["mysite"] == "https://example.net"


def test_open_settings_opens_the_window(feat, calls):
    assert feat.handle("open git settings", "KEY") == "Opening HeyIsland settings."
    assert calls[-1][0] == "/usr/bin/python3" and calls[-1][1].endswith("app.py") and calls[-1][2:] == ("--settings", "git")


def test_keys_saved_in_the_app_are_picked_up(feat, monkeypatch, tmp_path):
    secrets = tmp_path / "secrets.env"
    monkeypatch.setattr(F.settings, "SECRETS", secrets)
    feat.handle("what time is it", "KEY")
    secrets.write_text("TELEGRAM_BOT_TOKEN=1:abc\nTELEGRAM_CHAT_ID=42\n")
    monkeypatch.setattr(F.settings, "secret", lambda name, cfg=None: {"TELEGRAM_BOT_TOKEN": "1:abc",
                                                                       "TELEGRAM_CHAT_ID": "42"}.get(name))
    feat.handle("what time is it", "KEY")
    assert (feat.tg_token, feat.tg_chat) == ("1:abc", "42")


@pytest.fixture
def phone(feat, monkeypatch):
    feat.tg_token, feat.tg_chat = "1:abc", "42"
    feat.files_sent = []
    monkeypatch.setattr(feat, "send_phone_file",
                        lambda name, data, caption="", photo=False: feat.files_sent.append((name, photo)) or True)
    monkeypatch.setattr(F.look, "screenshot", lambda whole=False: b"\xff\xd8jpeg")
    return feat


def test_send_screenshot_to_phone(phone):
    assert phone.handle("send a screenshot to my phone", "KEY") is F.ASYNC
    assert phone.started[-1] == ("_send_screenshot", (True, ""))
    assert phone.handle("send this window to my phone", "KEY") is F.ASYNC
    assert phone.started[-1] == ("_send_screenshot", (False, ""))
    phone._send_screenshot(True)
    assert phone.files_sent == [("screenshot.jpg", True)]


def test_send_file_to_phone(phone, monkeypatch, tmp_path):
    doc = tmp_path / "Resume_Sam.pdf"
    doc.write_bytes(b"%PDF")
    monkeypatch.setattr(phone.files, "_search", lambda tokens, kind: [doc] if tokens == ["resume"] else [])
    assert phone.handle("send my resume to my phone", "KEY") is F.ASYNC
    assert phone.started[-1] == ("_send_files", ([doc], ""))
    phone._send_files([doc])
    assert phone.files_sent == [("Resume_Sam.pdf", False)]
    with pytest.raises(F.Failed):
        phone.handle("send the file xyzzy to my phone", "KEY")


def test_words_that_are_not_files_are_sent_as_text(phone, monkeypatch):
    monkeypatch.setattr(phone.files, "_search", lambda tokens, kind: [])
    assert phone.handle("send my love to my phone", "KEY") == "Sent to your phone: my love"
    assert phone.sent[-1] == "my love"
    assert phone.handle("send buy milk to my phone", "KEY") == "Sent to your phone: buy milk"


def test_phone_media_needs_setup(feat):
    feat.tg_token = None
    with pytest.raises(F.Failed, match="Phone"):
        feat.handle("send a screenshot to my phone", "KEY")


def test_island_files_commands(feat, calls, monkeypatch, tmp_path):
    monkeypatch.setattr(F.phonelink, "recent", lambda n=5: [
        {"time": "2026-12-17T08:15:00", "kind": "photo", "name": "p.jpg", "path": str(tmp_path / "p.jpg")},
        {"time": "2026-12-17T08:10:00", "kind": "link", "text": "https://example.com"}])
    (tmp_path / "p.jpg").write_bytes(b"x")
    feat.cfg["phone"] = {"inbox": str(tmp_path / "Island Files")}
    assert feat.handle("open island files", "KEY") == "Opening Island Files."
    assert feat.handle("what did i get from my phone", "KEY") is F.ASYNC
    assert feat.handle("open the last photo from my phone", "KEY") == "Opening p.jpg."
    put = []
    monkeypatch.setattr(feat.clipboard, "put", put.append)
    assert feat.handle("copy the last link from my phone", "KEY") == "Copied."
    assert put == ["https://example.com"]


@pytest.mark.parametrize("said, raw, msg", [
    ("message my phone i'll be late", "message my phone I'll be late", "I'll be late"),
    ("text my phone saying call ravi at 5", "Text my phone, saying call Ravi at 5.", "call Ravi at 5."),
    ("tell my phone that the build is done", "tell my phone that the build is done", "the build is done"),
    ("send to my phone buy milk and eggs", "send to my phone buy milk and eggs", "buy milk and eggs"),
    ("send a message to my phone saying meeting moved to 4", "send a message to my phone saying Meeting moved to 4",
     "Meeting moved to 4"),
])
def test_custom_spoken_messages_keep_what_was_said(phone, said, raw, msg):
    assert phone.handle(said, "KEY", raw=raw) == f"Sent to your phone: {msg}"
    assert phone.sent[-1] == msg


@pytest.mark.parametrize("said", ["send a message to my phone", "message my phone", "write a message to my phone",
                                  "send a custom message to my phone"])
def test_typing_box_for_a_message(phone, said):
    assert phone.handle(said, "KEY") is F.ASYNC
    assert phone.started[-1] == ("_compose", ())


def test_typing_box_sends_text_and_files(phone, monkeypatch, tmp_path):
    doc = tmp_path / "a.pdf"
    doc.write_bytes(b"x")
    out = json.dumps({"text": "Hello from the box", "files": [str(doc)]})
    monkeypatch.setattr(F.subprocess, "run", lambda *a, **k: type("R", (), {"stdout": out})())
    phone._compose()
    assert phone.sent[-1] == "Hello from the box" and phone.files_sent == [("a.pdf", False)]
    monkeypatch.setattr(F.subprocess, "run", lambda *a, **k: type("R", (), {"stdout": ""})())
    phone._compose()                                   # cancelled: nothing more sent
    assert len(phone.sent) == 1


@pytest.fixture
def selected(phone, monkeypatch, tmp_path):
    pics = [tmp_path / "beach.jpg", tmp_path / "notes.pdf"]
    for p in pics:
        p.write_bytes(b"x")
    state = {"front": {"thunar"}, "paths": pics}
    monkeypatch.setattr(phone, "_selected_files",
                        lambda: list(state["paths"]) if state["front"] & phone.FILE_MANAGERS else None)
    return state


@pytest.mark.parametrize("said", ["send this photo to my phone", "send these files to my phone", "send this to my phone",
                                  "send the selected files to my phone", "send it to my phone"])
def test_send_selected_files(selected, phone, said):
    assert phone.handle(said, "KEY") is F.ASYNC
    name, (paths, cap) = phone.started[-1]
    assert name == "_send_files" and [p.name for p in paths] == ["beach.jpg", "notes.pdf"] and cap == ""


def test_selected_photo_with_caption(selected, phone):
    phone.handle("send this photo to my phone saying look at this view", "KEY",
                 raw="send this photo to my phone saying Look at this view!")
    assert phone.started[-1][1][1] == "Look at this view!"
    phone._send_files(selected["paths"], "Look at this view!")
    assert phone.files_sent == [("beach.jpg", True), ("notes.pdf", False)]


def test_selected_without_a_file_manager(selected, phone):
    selected["front"] = {"firefox"}
    with pytest.raises(F.Failed, match="file manager"):
        phone.handle("send this photo to my phone", "KEY")
    assert phone.handle("send this to my phone", "KEY") == "Sent to your phone."     # selected text instead
    assert phone.sent[-1] == "📎 some selected text"


def test_nothing_selected(selected, phone):
    selected["paths"] = []
    with pytest.raises(F.Failed, match="Nothing selected"):
        phone.handle("send this file to my phone", "KEY")


def test_selected_files_reads_the_copy_and_puts_the_clipboard_back(feat, monkeypatch, tmp_path):
    pic = tmp_path / "a b.jpg"
    pic.write_bytes(b"x")
    monkeypatch.setattr(F.Features, "_active_class", staticmethod(lambda: {"thunar"}))
    clip = feat.clipboard
    restored = []
    monkeypatch.setattr(clip, "snapshot", lambda: ("UTF8_STRING", b"my old copy"))
    monkeypatch.setattr(clip, "restore", restored.append)
    monkeypatch.setattr(clip, "put", lambda text: None)
    monkeypatch.setattr(F, "key", lambda *k: None)
    monkeypatch.setattr(F.time, "sleep", lambda s: None)
    monkeypatch.setattr(F, "run", lambda *a, **k: f"file://{str(pic).replace(' ', '%20')}" if "text/uri-list" in a else "")
    assert feat._selected_files() == [pic]
    assert restored == [("UTF8_STRING", b"my old copy")] and clip.paused is False
    monkeypatch.setattr(F.Features, "_active_class", staticmethod(lambda: {"firefox"}))
    assert feat._selected_files() is None


def test_recent_screenshot_prefers_the_newest(phone, monkeypatch, tmp_path):
    shot = tmp_path / "Screenshot_1.png"
    shot.write_bytes(b"x")
    monkeypatch.setattr(phone, "_latest_saved_screenshot", lambda: shot)
    monkeypatch.setattr(phone.clipboard, "image", lambda: ("image.png", b"\x89PNGdata"))
    phone.clipboard.image_at = shot.stat().st_mtime + 5            # copied after saving
    assert phone.handle("send this screenshot to my phone", "KEY") is F.ASYNC
    assert phone.started[-1][0] == "_send_image"
    phone.clipboard.image_at = 1                                    # an old copy
    phone.handle("send the screenshot i just took to my phone", "KEY")
    assert phone.started[-1] == ("_send_files", ([shot], ""))


def test_copied_image_is_sent_when_the_clipboard_has_no_text(phone, calls, monkeypatch):
    monkeypatch.setattr(phone.clipboard, "image", lambda: ("image.png", b"\x89PNGdata"))
    assert phone.handle("send what i copied to my phone", "KEY") is F.ASYNC
    phone._send_image(("image.png", b"\x89PNGdata"))
    assert phone.files_sent == [("image.png", True)]


@pytest.mark.parametrize("text, cmd, said", [
    ("Hey Island, message my phone I'll call Ravi.", "message my phone i'll call ravi", "message my phone I'll call Ravi"),
    ("hey   island send X", "send x", "send X"),
])
def test_original_wording(text, cmd, said):
    from triggers import original
    assert original(text, cmd) == said


def test_reminders_are_saved_all_or_nothing(feat, monkeypatch):
    feat._save([{"at": 1, "what": "a"}])
    real = F.Path.replace

    def crash(self, target):
        raise OSError("power cut")
    monkeypatch.setattr(F.Path, "replace", crash)
    with pytest.raises(OSError):
        feat._save([{"at": 2, "what": "b"}])
    monkeypatch.setattr(F.Path, "replace", real)
    assert feat._load() == [{"at": 1, "what": "a"}]          # the old reminders are still there


def test_build_timeout_stops_the_whole_build(feat, tmp_path, monkeypatch):
    import os as _os
    monkeypatch.setattr(F, "LAST_RUN", tmp_path / "last_run.log")
    feat.cfg["dev"] = {"timeout_minutes": 0.08}              # about 5 s: a login shell can be slow to start on CI
    pidfile = tmp_path / "child.pid"
    feat._dev_job("run the tests", f"sleep 60 & echo $! > {pidfile}; wait", tmp_path)
    child = int(pidfile.read_text())
    time.sleep(0.3)
    try:
        _os.kill(child, 0)
        alive = open(f"/proc/{child}/stat").read().split()[2] != "Z"
    except OSError:
        alive = False
    assert not alive, "the build's child process kept running"
    assert "[timed out]" in (tmp_path / "last_run.log").read_text()
