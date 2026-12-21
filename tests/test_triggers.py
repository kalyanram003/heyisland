import pytest

from triggers import trigger


@pytest.mark.parametrize("said, expected", [
    ("Hey, open YouTube.", "open youtube"),
    ("Hey open YouTube", "open youtube"),
    ("Hey Jarvis, pause the video.", "pause the video"),
    ("Hey Island, next song", "next song"),
    ("Jarvis, next song", "next song"),
    ("Hey, what's the dollar rate?", "what's the dollar rate"),
    ("Hay, scroll down.", "scroll down"),
    ("Hey, work mode.", "work mode"),
    ("Hey, remind me in 10 minutes to stretch", "remind me in 10 minutes to stretch"),
])
def test_acts_on_hey_commands(said, expected):
    assert trigger(said, None) == expected


@pytest.mark.parametrize("said", ["Hey.", "Hey Jarvis.", "Hey Island!"])
def test_bare_wake_phrase_waits_for_the_command(said):
    assert trigger(said, None) == ""


@pytest.mark.parametrize("said", [
    "Hey guys, welcome back to my channel.",
    "Hey, what's up guys?",
    "Hey mom, I'm coming.",
    "Open YouTube.",
    "I said hey to him",
])
def test_ignores_chatter(said):
    assert trigger(said, None) is None


def test_after_strong_wake_anything_counts():
    assert trigger("Mom, where is my phone?", "strong") == "mom, where is my phone"


def test_after_bare_hey_only_commands_count():
    assert trigger("Mom, where is my phone?", "weak") is None
    assert trigger("Open YouTube.", "weak") == "open youtube"


# ---------- the quick gate: worth a second, accurate listen? ----------
from triggers import maybe_trigger  # noqa: E402


@pytest.mark.parametrize("quick", [
    "Hey, open YouTube.", "Hay open YouTube", "A, open YouTube in Brave.", "Hi open chrome", "They open hotstar",
    "Okay Jarvis, pause", "Hey Ireland, what's the time?", "Hey, Siri, open YouTube", "Hey Travis next tab",
    "Hey!", "Eh, open YouTube.", "Hey-open YouTube",
])
def test_gate_lets_likely_commands_through(quick):
    assert maybe_trigger(quick)


@pytest.mark.parametrize("quick", [
    "So I was telling him about the movie", "and then they went home", "Thank you for watching.",
    "I don't know what happened yesterday", "",
])
def test_gate_drops_ordinary_talk(quick):
    assert not maybe_trigger(quick)


@pytest.mark.parametrize("said", [
    "He is coming tomorrow", "They are watching the match", "Hi, how are you?", "Hello, can you hear me?",
    "The service was slow", "Ireland is beautiful", "Okay what is that",
])
def test_ordinary_talk_never_becomes_a_command(said):
    """The loose gate only buys a second listen; only a real "hey ..." becomes a command."""
    assert trigger(said, None) is None


@pytest.mark.parametrize("said, cmd", [
    ("Hey, boss.", "pause"), ("Hey, next step.", "next tab"), ("Hey, nude.", "mute"),
    ("Hey, full-screen.", "full screen"), ("Hey, revine 10 seconds", "rewind 10 seconds"),
])
def test_misheard_commands_after_hey(said, cmd):
    assert trigger(said, None) == cmd


def test_misheard_hey_end_to_end(calls):
    import commands
    assert commands.handle(trigger("Hey, boss.", None)) == "Paused."


@pytest.mark.parametrize("text, cmd", [
    ("A, open YouTube in Brave.", "open youtube in brave"),
    ("Open Hotstar in Chrome.", "open hotstar in chrome"),
    ("Hi, I was saying", None),
])
def test_accurate_command(text, cmd):
    from triggers import accurate_command
    assert accurate_command(text) == cmd


@pytest.mark.parametrize("said", ["Hey! What?", "Hey, why?", "Hey, how?", "Hey... go!"])
def test_a_bare_question_word_is_not_a_command(said):
    assert trigger(said, None) is None        # heard in a film clip (tools/eval_speech.py)
