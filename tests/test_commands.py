import pytest

import commands


@pytest.mark.parametrize("said, reply, action", [
    ("pause the video", "Paused.", ("playerctl", "pause")),
    ("play", "Resuming.", ("playerctl", "play")),
    ("next song", "Next.", ("playerctl", "next")),
    ("skip 30 seconds", "Forward 30 seconds.", ("playerctl", "position", "30+")),
    ("rewind ten seconds", "Back 10 seconds.", ("playerctl", "position", "10-")),
    ("volume up", "Louder.", ("pactl", "set-sink-volume", "@DEFAULT_SINK@", "+10%")),
    ("set volume to 40", "Done.", ("pactl", "set-sink-volume", "@DEFAULT_SINK@", "40%")),
    ("scroll to the top", "Top.", ("key", "Home")),
    ("new tab", "New tab.", ("key", "ctrl+t")),
    ("close this tab", "Tab closed.", ("key", "ctrl+w")),
])
def test_instant_commands(calls, said, reply, action):
    assert commands.handle(said) == reply
    assert calls[0] == action


def test_open_known_site(calls):
    assert commands.handle("open youtube") == "Opening youtube."
    assert calls == [("browser", "https://www.youtube.com")]


def test_open_any_domain(calls):
    commands.handle("open example.org")
    assert calls == [("browser", "https://example.org")]


def test_unknown_app_fails_clearly(calls):
    with pytest.raises(commands.Failed):
        commands.handle("open definitely-not-an-app-xyz")


def test_youtube_play(monkeypatch):
    monkeypatch.setattr(commands, "youtube", lambda q: f"yt:{q}")
    assert commands.handle("play lofi music") == "yt:lofi music"
    assert commands.handle("play Arijit Singh songs on YouTube") == "yt:arijit singh songs"


@pytest.mark.parametrize("question", ["what is the capital of france", "tell me a joke"])
def test_questions_are_not_commands(calls, question):
    assert commands.handle(question) is None


def test_bare_wake_phrase_is_a_quiet_failure():
    with pytest.raises(commands.Failed, match="^$"):
        commands.handle("hey jarvis")


def test_take_screenshot(calls, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr(commands.shutil, "which", lambda name: "/usr/bin/scrot" if name == "scrot" else None)
    reply = commands.handle("hey jarvis, take a screenshot")
    assert reply.startswith("Screenshot saved to ")
    assert len(calls) == 1
    assert calls[0][:2] == ("scrot", "-o")
    assert "Pictures" in calls[0][2]


def test_take_screenshot_missing_tool(monkeypatch):
    monkeypatch.setattr(commands.shutil, "which", lambda _name: None)
    with pytest.raises(commands.Failed, match="scrot"):
        commands.handle("take a screenshot")


def test_brightness_up_and_down(calls, monkeypatch):
    monkeypatch.setattr(commands.shutil, "which", lambda name: "/usr/bin/brightnessctl" if name == "brightnessctl" else None)
    assert commands.handle("brightness up") == "Brighter."
    assert commands.handle("brightness down") == "Dimmer."
    assert calls == [("brightnessctl", "set", "+10%"), ("brightnessctl", "set", "10%-")]


def test_brightness_missing_tool(monkeypatch):
    monkeypatch.setattr(commands.shutil, "which", lambda _name: None)
    with pytest.raises(commands.Failed, match="brightnessctl"):
        commands.handle("brightness up")
