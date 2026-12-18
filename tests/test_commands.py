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


def test_whats_playing(monkeypatch):
    monkeypatch.setattr(commands.shutil, "which", lambda name: "/usr/bin/playerctl" if name == "playerctl" else None)
    monkeypatch.setattr(commands, "run", lambda *a, **k: "Clair de Lune - Debussy" if a[:2] == ("playerctl", "metadata") else "")
    assert commands.handle("hey jarvis, what's playing") == "Clair de Lune - Debussy"


def test_whats_playing_nothing_or_missing_tool(monkeypatch):
    monkeypatch.setattr(commands.shutil, "which", lambda _name: None)
    with pytest.raises(commands.Failed, match="playerctl is not installed"):
        commands.handle("what's playing")

    monkeypatch.setattr(commands.shutil, "which", lambda _name: "/usr/bin/playerctl")
    monkeypatch.setattr(commands, "run", lambda *a, **k: "")
    with pytest.raises(commands.Failed, match="Nothing is playing"):
        commands.handle("what's playing")


def test_minimise_all(calls, monkeypatch):
    monkeypatch.setattr(commands.shutil, "which", lambda name: "/usr/bin/wmctrl" if name == "wmctrl" else None)
    assert commands.handle("hey island, minimise all") == "Showing desktop."
    assert calls == [("wmctrl", "-k", "on")]


def test_minimise_all_missing_tool(monkeypatch):
    monkeypatch.setattr(commands.shutil, "which", lambda _name: None)
    with pytest.raises(commands.Failed, match="wmctrl or xdotool"):
        commands.handle("minimize all")
