"""Trigger rules: which sentences HeyIsland acts on. Pure Python, no audio, easy to test."""
import re

# "Hey Jarvis" is the ready-made openWakeWord model; "Hey Island" is matched from the transcript.
STRONG = re.compile(r"^(?:(?:hey|hay|hi|ok|okay|yo)\s+)?(?:jarvis|jervis|travis|charvis|island|hey island)\b[\s,.!?]*")
WEAK = re.compile(r"^(?:hey|hay|hei)\b[\s,.!?]*")
INTENT = re.compile(
    r"^(open|launch|start|close|quit|switch|go|play|pause|stop|resume|continue|next|previous|skip|"
    r"shut|exit|lower|raise|increase|decrease|reopen|undo|redo|weather|lock|minimi[sz]e|take|brightness|maximi[sz]e|unmaximi[sz]e|restore|hide|snap|move|zoom|"
    r"bookmark|bring|reset|"
    r"rewind|forward|volume|louder|quieter|mute|unmute|scroll|new tab|refresh|reload|full ?screen|"
    r"search|google|look up|download|youtube|show|set|turn|like this video$|"
    r"what|what's|whats|who|who's|when|where|why|how|which|is|are|was|were|can|could|do|does|did|"
    r"will|should|tell|check|give|find|define|explain|convert|calculate|"
    r"summari[sz]e|fix|correct|make|rewrite|translate|reply|write|paste|send|remind|timer|cancel|clear|"
    r"note|take a note|remember|read|list|run|build|git|project|reload|edit|switch to|"
    r"locate|look for|copy|free|commit|review|restart|kill|tldr|message|text|\w+ mode)\b")
# What Whisper writes for short commands it mishears, from recorded clips (tools/eval_speech.py --show).
# Only whole short sentences or the first words, so a real question is never rewritten.
MISHEARD = [
    (r"^(boss|paws|pose|pours|pass)$", "pause"),
    (r"^next (step|tap|tub)$", "next tab"),
    (r"^previous (step|tap|tub)$", "previous tab"),
    (r"^new (tap|tub)$", "new tab"),
    (r"^close (tap|tub)$", "close tab"),
    (r"^nude$", "mute"),
    (r"^(i'm mute|un mute|on mute)$", "unmute"),
    (r"^(revine|re-wind|rewine)\b", "rewind"),
    (r"^fitch to\b", "switch to"),
    (r"\bfull-screen\b", "full screen"),
    (r"\b(breve|brev)\b", "brave"),
    (r"\byou tube\b", "youtube"),
]


def unmishear(t):
    for pat, fix in MISHEARD:
        t = re.sub(pat, fix, t)
    return t


BARE = {"what", "whats", "what's", "who", "why", "how", "where", "when", "which", "is", "are", "was", "can", "do",
        "did", "will", "should", "tell", "check", "give", "find", "make", "read", "show", "go", "set", "turn", "start"}
CHATTER = re.compile(r"\b(guys|everyone|everybody|welcome back|subscribe|what's up|whats up)\b")


def clean(text):
    return re.sub(r"\s+", " ", text.lower().replace("’", "'")).strip()


def original(text, cmd):
    """The command as it was said (capitals kept), for things like a message to send to your phone."""
    said = re.sub(r"\s+", " ", text.replace("’", "'")).strip()
    low = clean(text)
    i = low.rfind(cmd) if cmd else -1
    if i < 0 or len(said) != len(low):
        return cmd
    return said[i:i + len(cmd)]


def trigger(text, armed):
    """Return the command after the trigger, "" for a bare trigger, or None to ignore.
    armed: "strong" after "Hey Jarvis"/"Hey Island" (take anything), "weak" after a bare "hey"."""
    t = clean(text)
    m = STRONG.match(t)
    if m:
        return unmishear(t[m.end():].strip(" ,.!?"))
    m = WEAK.match(t)
    if m:
        rest = unmishear(t[m.end():].strip(" ,.!?"))
        if not rest:
            return ""
        if rest in BARE:                     # "Hey! What?" in a film is not a question to answer
            return None
        if INTENT.match(rest) and not CHATTER.search(rest):
            return rest
        return None
    rest = unmishear(t.strip(" ,.!?"))
    if armed == "strong":
        return rest
    if armed == "weak" and INTENT.match(rest) and not CHATTER.search(rest):
        return rest
    return None


# What the fast first-pass model writes for "hey" and the wake names when it mishears them.
LOOSE_HEY = {"hey", "hay", "hei", "heh", "hi", "he", "a", "eh", "ey", "ay", "aye", "they", "okay", "ok", "hello", "yo"}
LOOSE_NAME = re.compile(r"\b(jarvis|jervis|travis|charvis|service|island|ireland|iceland|highland|siri)\b")


def maybe_trigger(quick):
    """Is the fast model's transcript worth a second listen with the accurate model?
    Looser than trigger(): a misheard "hey" must not drop the whole command."""
    if trigger(quick, None) is not None:
        return True
    words = re.sub(r"[^\w' ]", " ", clean(quick)).split()
    if not words:
        return False
    if LOOSE_NAME.search(" ".join(words[:3])):
        return True
    rest = unmishear(" ".join(words[1:]))
    return words[0] in LOOSE_HEY and bool(rest) and bool(INTENT.match(rest)) and not CHATTER.search(rest)



def accurate_command(text):
    """The command from the accurate transcript when only the fast one had the "hey" (it is the
    fast one that decides a trigger was said): "A, open YouTube in Brave" -> "open youtube in brave"."""
    words = re.sub(r"[^\w' ]", " ", clean(text)).split()
    if words and words[0] in LOOSE_HEY:
        words = words[1:]
    rest = unmishear(" ".join(words))
    return rest if rest and INTENT.match(rest) else None
