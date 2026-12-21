import pytest

import clipboard as C


class Fail(Exception):
    pass


@pytest.fixture
def clip(monkeypatch):
    state = {"text": "", "targets": "UTF8_STRING\nTARGETS"}

    def fake_run(*a, wait=True):
        return state["targets"] if "TARGETS" in a else state["text"]

    h = C.ClipboardHistory(fake_run, size=5)
    h.state = state
    h.keys = []
    h.put_calls = []
    monkeypatch.setattr(h, "put", lambda text: h.put_calls.append(text))
    monkeypatch.setattr(C.time, "sleep", lambda s: None)
    return h


def copy(h, text, targets=None):
    h.state["text"] = text
    if targets:
        h.state["targets"] = targets
    h.check()


def say(h, text):
    return h.handle(text, lambda *k: h.keys.append(k), Fail)


def test_keeps_last_five_newest_first(clip):
    for i in range(7):
        copy(clip, f"item {i}")
    assert list(clip.items) == ["item 6", "item 5", "item 4", "item 3", "item 2"]


def test_repeat_copy_moves_to_top(clip):
    for t in ("a", "b", "a"):
        copy(clip, t)
        clip._last = None
    assert list(clip.items) == ["a", "b"]


def test_skips_password_manager_copies(clip):
    copy(clip, "hunter2", targets="UTF8_STRING\nx-kde-passwordManagerHint")
    assert not clip.items


def test_list(clip):
    copy(clip, "first thing")
    copy(clip, "second thing")
    kind, title, items = say(clip, "what did i copy")
    assert kind == "pick" and items == ["second thing", "first thing"]


@pytest.mark.parametrize("said", ["show my clipboard", "open my clipboard", "clipboard history",
                                  "open the clipboard history", "paste from my clipboard", "what's on my clipboard"])
def test_phrases_open_the_picker(clip, said):
    copy(clip, "x")
    assert say(clip, said)[0] == "pick"


def test_empty_history_says_so(clip):
    assert say(clip, "show my clipboard") == ("answer", "Clipboard history", "Nothing copied yet.")


def test_hand_over_is_private_and_readable(tmp_path, monkeypatch):
    import json
    import os
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    path = C.hand_over(["a", "b " * 20000])
    assert os.path.dirname(path) == str(tmp_path) and os.stat(path).st_mode & 0o777 == 0o600
    assert json.load(open(path)) == ["a", "b " * 20000]


def test_paste_by_number(clip):
    copy(clip, "old")
    copy(clip, "new")
    assert say(clip, "paste the second one").startswith("Pasted: old")
    assert clip.put_calls == ["old"] and clip.keys == [("ctrl+v",)]


def test_copy_by_number_does_not_paste(clip):
    copy(clip, "old")
    copy(clip, "new")
    say(clip, "copy the second one")
    assert clip.put_calls == ["old"] and clip.keys == []


def test_paste_link_i_copied(clip):
    copy(clip, "https://example.com/page")
    copy(clip, "some text")
    say(clip, "paste the link i copied")
    assert clip.put_calls == ["https://example.com/page"]


def test_number_too_big(clip):
    copy(clip, "only one")
    with pytest.raises(Fail):
        say(clip, "paste the fourth one")


def test_clear(clip):
    copy(clip, "x")
    assert say(clip, "clear my clipboard history") == "Clipboard history cleared."
    assert not clip.items


def test_disabled(clip):
    clip.configure({"clipboard": {"enabled": False}})
    with pytest.raises(Fail):
        say(clip, "what did i copy")


@pytest.mark.parametrize("said", ["paste it", "copy this", "open the second one", "paste"])
def test_leaves_other_phrases_alone(clip, said):
    assert say(clip, said) is None


def test_copied_image_time_is_tracked(monkeypatch):
    import time as _t

    import clipboard as C
    state = {"text": "", "targets": "TARGETS image/png"}
    h = C.ClipboardHistory(lambda *a, **k: state["targets"] if "TARGETS" in a else state["text"])
    h.check()
    assert h.image_at == 1                       # already there when HeyIsland started
    state["targets"] = "TARGETS UTF8_STRING"
    state["text"] = "hello"
    h.check()
    state.update(text="", targets="TARGETS image/png")
    h.check()
    assert abs(h.image_at - _t.time()) < 2       # a new copy
