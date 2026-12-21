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


def test_lock_screen(calls, monkeypatch):
    monkeypatch.setattr(commands.shutil, "which", lambda name: "/usr/bin/xflock4" if name == "xflock4" else None)
    assert commands.handle("hey jarvis, lock the screen") == "Locking the screen."
    assert calls == [("xflock4",)]


def test_lock_screen_falls_back_to_loginctl(calls, monkeypatch):
    monkeypatch.setattr(commands.shutil, "which", lambda name: "/usr/bin/loginctl" if name == "loginctl" else None)
    assert commands.handle("lock my screen") == "Locking the screen."
    assert calls == [("loginctl", "lock-session")]


def test_lock_screen_missing_tool_fails_clearly(monkeypatch):
    monkeypatch.setattr(commands.shutil, "which", lambda _name: None)
    with pytest.raises(commands.Failed, match="No screen locker found"):
        commands.handle("lock the screen")


def test_open_downloads(calls, monkeypatch):
    monkeypatch.setattr(commands.shutil, "which", lambda name: "/usr/bin/xdg-open" if name == "xdg-open" else None)
    assert commands.handle("hey island, open my downloads") == "Opening Downloads."
    assert calls == [("xdg-open", commands.DOWNLOADS)]


def test_open_downloads_missing_tool_fails_clearly(monkeypatch):
    monkeypatch.setattr(commands.shutil, "which", lambda _name: None)
    with pytest.raises(commands.Failed, match="xdg-open is not installed"):
        commands.handle("open my downloads")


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


def test_take_screenshot(calls, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr(commands.shutil, "which", lambda name: "/usr/bin/scrot" if name == "scrot" else None)
    reply = commands.handle("hey jarvis, take a screenshot")
    assert reply == "Screenshot saved to Pictures."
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
# ---------- "open X in <browser>" ----------
@pytest.fixture
def launched(calls, monkeypatch):
    """Pretend Chrome, Brave and Firefox are installed; record the launches."""
    installed = {"google-chrome", "brave-browser", "firefox"}
    monkeypatch.setattr(commands.shutil, "which", lambda b: f"/usr/bin/{b}" if b in installed else None)
    monkeypatch.setattr(commands, "raise_window", lambda cls: calls.append(("raise", cls)))
    return calls


@pytest.mark.parametrize("said, binary, url", [
    ("open youtube in brave", "brave-browser", "https://www.youtube.com"),
    ("open youtube on brave browser", "brave-browser", "https://www.youtube.com"),
    ("open hotstar in chrome", "google-chrome", "https://www.hotstar.com"),
    ("open hot star in google chrome", "google-chrome", "https://www.hotstar.com"),
    ("open gmail with firefox", "firefox", "https://mail.google.com"),
    ("open github.com in chrome.", "google-chrome", "https://github.com"),
    ("open youtube in brave's", "brave-browser", "https://www.youtube.com"),
])
def test_open_site_in_named_browser(launched, said, binary, url):
    assert commands.handle(said)
    assert (binary, url) in launched


def test_open_unknown_site_in_browser_opens_the_first_result(launched):
    commands.handle("open zerodha kite in brave")
    assert ("brave-browser", "https://duckduckgo.com/?q=%5Czerodha%20kite") in launched


def test_open_in_browser_brings_that_browser_forward(launched):
    commands.handle("open youtube in brave")
    assert ("raise", "brave-browser") in launched


def test_open_in_missing_browser_says_so(launched):
    with pytest.raises(commands.Failed, match="Opera"):
        commands.handle("open youtube in opera")


def test_search_in_named_browser(launched):
    commands.handle("search for weather in hyderabad in chrome")
    assert ("google-chrome", "https://duckduckgo.com/?q=weather%20in%20hyderabad") in launched


def test_misheard_site_names_snap_to_known_ones(calls):
    commands.handle("open you tube")
    commands.handle("open hotstar")
    assert calls == [("browser", "https://www.youtube.com"), ("browser", "https://www.hotstar.com")]


def test_switch_to_browser_uses_its_window_class(launched):
    commands.handle("switch to brave")
    assert ("raise", "brave-browser") in launched


def test_open_in_browser_is_not_taken_by_other_features(launched, monkeypatch, tmp_path):
    import features
    f = features.Features(lambda *a, **k: None, lambda kind: None)
    assert f.handle("open youtube in brave", None) is None      # falls through to commands.handle


# ---------- near misses snap to the command, instead of going to the AI as a question ----------
@pytest.mark.parametrize("heard, reply", [
    ("boss", "Paused."),                  # all seen in recorded clips (tools/eval_speech.py)
    ("next step", "Next tab."),
    ("previous tap", "Previous tab."),
    ("nude", "Done."),
    ("revine 10 seconds", "Back 10 seconds."),
    ("open breve", "Opening brave."),
    ("full-screen", "Done."),
])
def test_misheard_commands_snap(calls, monkeypatch, heard, reply):
    monkeypatch.setattr(commands, "open_thing", lambda name: f"Opening {name}.")
    assert commands.handle(heard) == reply


@pytest.mark.parametrize("question", ["what is 12 times 15", "who is the boss of tesla", "explain next steps"])
def test_questions_do_not_snap(calls, question):
    assert commands.handle(question) is None


# ---------- phrases that went nowhere or claimed a success that didn't happen ----------
@pytest.mark.parametrize("said, reply, action", [
    ("go to tab two", "Tab 2.", ("key", "ctrl+2")),
    ("reopen tab", "Tab reopened.", ("key", "ctrl+shift+t")),
    ("undo", "Undone.", ("key", "ctrl+z")),
    ("exit full screen", "Done.", ("key", "Escape")),
    ("skip ahead two minutes", "Forward 120 seconds.", ("playerctl", "position", "120+")),
    ("lower the volume by ten", "Quieter.", ("pactl", "set-sink-volume", "@DEFAULT_SINK@", "-10%")),
    ("raise the volume by 20", "Louder.", ("pactl", "set-sink-volume", "@DEFAULT_SINK@", "+20%")),
])
def test_more_instant_commands(calls, said, reply, action):
    assert commands.handle(said) == reply
    assert calls[0] == action


def test_open_with_an_article_and_folders(calls):
    assert commands.handle("open the terminal") == "Opening terminal."
    commands.handle("open downloads")
    assert calls[-1][0] == "xdg-open" and calls[-1][1].endswith("/Downloads")


def test_switch_to_a_missing_window_says_so(calls, monkeypatch):
    monkeypatch.setattr(commands, "window_exists", lambda name: False)
    with pytest.raises(commands.Failed, match="No window"):
        commands.handle("go to sleep")


@pytest.mark.parametrize("said", ["hey, shut down jarvis", "hey, exit full screen", "hey, lower the volume by ten",
                                  "hey, reopen tab", "hey, undo", "hey, raise the volume"])
def test_these_count_as_commands_after_hey(said):
    from triggers import trigger
    assert trigger(said, None)


def test_every_offline_phrase_in_the_app_is_a_command():
    """Each "try saying" phrase the app shows for an offline feature must pass the trigger."""
    import catalog
    from triggers import trigger
    for f in catalog.FEATURES:
        for p in f["say"]:
            assert trigger("hey, " + p, None), p
