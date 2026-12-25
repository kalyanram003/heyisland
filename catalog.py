"""Every HeyIsland feature in one place: what it does, what it needs and what to say.

The app's Features page and Home suggestions are built from this list, and a test checks that
the README names every feature, so the app and the docs can't drift apart.
Standard library only (the app runs on the system Python).

needs:   "offline" works without any key, "groq" needs a Groq key, "phone" needs the Telegram setup
setup:   a page of the app ("phone", "ai") or a settings section ("files", "routines", ...) to open, or None
"""

FEATURES = [
    {"id": "media", "name": "Music and video", "icon": "media-playback-start-symbolic", "needs": "offline",
     "what": "Control whatever is playing, in any app or browser tab.",
     "say": ["pause", "play", "next", "skip 30 seconds", "volume up", "set volume to 40", "mute", "full screen", "what's playing"],
     "setup": None},
    {"id": "browser", "name": "Browser and YouTube", "icon": "web-browser-symbolic", "needs": "offline",
     "what": "Open sites in any browser, search, move around and close tabs, zoom, bookmark, find on the page, "
             "play any song or video on YouTube and download videos. Add \"in Chrome\" or \"in Brave\" to use "
             "that browser. To like a video, focus the browser and set like_key in [browser] to an extension's Like shortcut.",
     "say": ["open YouTube", "open YouTube in Brave", "play lofi music", "search for weather in Hyderabad", "scroll down", "new tab",
             "close the current tab", "switch to the next tab in Chrome", "go back", "zoom in",
             "find pricing on this page", "download this video", "like this video"],
     "setup": "sites"},
    {"id": "apps", "name": "Apps and windows", "icon": "applications-system-symbolic", "needs": "offline",
     "what": "Open, switch to, minimise, maximise, restore, snap and close apps by name (or the window in front), "
             "open Downloads, lock the screen, minimise all windows, take a screenshot and change the brightness.",
     "say": ["open terminal", "open calculator", "open my downloads", "lock the screen", "minimise all", "take a screenshot",
             "brightness up", "brightness down", "switch to Firefox", "minimise this window", "maximise Chrome",
             "snap the terminal left", "bring back Chrome", "close Spotify"],
     "setup": "apps"},
    {"id": "questions", "name": "Questions and live answers", "icon": "dialog-question-symbolic", "needs": "groq",
     "what": "Ask anything. Live things like scores, prices and news are searched on the web. Exchange rates, "
             "weather and the time work without a key.",
     "say": ["what's the gold rate", "what's India's score", "explain black holes", "what's the dollar rate",
             "weather in Delhi", "what time is it"],
     "setup": "ai"},
    {"id": "selection", "name": "Selected text", "icon": "edit-select-all-symbolic", "needs": "groq",
     "what": "Select text anywhere, then explain, summarise, fix, shorten, translate or reply to it. The result is "
             "copied, ready to paste.",
     "say": ["explain this", "summarize this", "fix the grammar", "make this shorter", "translate this to Telugu",
             "reply to this", "paste it"],
     "setup": "ai"},
    {"id": "screen", "name": "Questions about your screen", "icon": "video-display-symbolic", "needs": "groq",
     "what": "Ask about the window in front (or the whole screen). It takes a screenshot only when you ask.",
     "say": ["what's this error on my screen", "explain what's on my screen", "what's on my whole screen"],
     "setup": "screen"},
    {"id": "pages", "name": "Read a web page", "icon": "text-x-generic-symbolic", "needs": "groq",
     "what": "Summarise the page open in your browser, or ask about it.",
     "say": ["summarise this page", "what's this article about", "what does this page say about pricing"],
     "setup": "page"},
    {"id": "files", "name": "Find and open files", "icon": "system-search-symbolic", "needs": "offline",
     "what": "Find files by a word in their name, even misspelled. Searches your usual folders, on this computer only.",
     "say": ["open my resume", "find my invoice", "open the second one", "where is my budget spreadsheet",
             "open the latest download", "open my last screenshot"],
     "setup": "files"},
    {"id": "clipboard", "name": "Clipboard history", "icon": "edit-paste-symbolic", "needs": "offline",
     "what": "Remembers your last few copies, in memory only (never saved, passwords skipped). "
             "\"Show my clipboard\" opens a list above the clock: click one, or type to filter and press Enter, to paste it.",
     "say": ["show my clipboard", "what did i copy", "paste the second one", "paste the link i copied", "clear my clipboard history"],
     "setup": "clipboard"},
    {"id": "routines", "name": "Routines", "icon": "view-list-symbolic", "needs": "offline",
     "what": "One phrase runs several steps: open apps and sites, set the volume, pause music.",
     "say": ["work mode", "start my day", "movie mode", "normal mode"],
     "setup": "routines"},
    {"id": "dev", "name": "Build and test", "icon": "utilities-terminal-symbolic", "needs": "offline",
     "what": "Run your project's tests and builds in the background and hear a short result.",
     "say": ["project my-api", "run the tests", "build", "git status", "what changed", "show the output"],
     "setup": "dev"},
    {"id": "apphelper", "name": "App helper", "icon": "network-server-symbolic", "needs": "offline",
     "what": "Check ports, start, stop and restart your app, and find the last error in its log. Explaining the "
             "error needs a Groq key.",
     "say": ["is port 8080 free", "what's on port 3000", "free port 8080", "start the app", "is my app running",
             "explain the last error"],
     "setup": "app"},
    {"id": "git", "name": "Git helper", "icon": "emblem-shared-symbolic", "needs": "groq",
     "what": "Write commit messages and pull request descriptions, review your changes. It never pushes.",
     "say": ["write a commit message", "review my changes", "write a pr description", "which branch",
             "what did i do today"],
     "setup": "git"},
    {"id": "reminders", "name": "Reminders and timers", "icon": "alarm-symbolic", "needs": "offline",
     "what": "Reminders pop up on the laptop, and on your phone too if it's set up.",
     "say": ["remind me in 25 minutes to stretch", "remind me at 5:30 pm to call mom", "set a timer for 10 minutes",
             "what are my reminders", "cancel all reminders"],
     "setup": None},
    {"id": "notes", "name": "Notes", "icon": "accessories-text-editor-symbolic", "needs": "offline",
     "what": "Quick notes by voice, kept in a file on this computer.",
     "say": ["note: ask about the deadline", "read my notes", "open my notes", "send my notes to my phone"],
     "setup": None},
    {"id": "tophone", "name": "Send to your phone", "icon": "send-to-symbolic", "needs": "phone",
     "what": "Send what you selected (files or text), the screenshot you just took, any file, or a message in your "
             "own words. \"Send a message to my phone\" opens a box to type it.",
     "say": ["send this photo to my phone", "send these files to my phone", "send this screenshot to my phone",
             "send my resume to my phone", "message my phone I'll be late", "send a message to my phone",
             "send this photo to my phone saying look at this", "send the link to my phone"],
     "setup": "phone"},
    {"id": "fromphone", "name": "Receive from your phone", "icon": "phone-symbolic", "needs": "phone",
     "what": "Send your HeyIsland bot text, links, photos, videos or files. They're saved in Island Files, text is "
             "copied, and you get a pop-up.",
     "say": ["open island files", "what did i get from my phone", "open the last photo from my phone",
             "copy the last link from my phone"],
     "setup": "phone"},
    {"id": "heyisland", "name": "HeyIsland itself", "icon": "emblem-system-symbolic", "needs": "offline",
     "what": "Open settings by voice, or turn HeyIsland off (the tray icon or Super+J turns it back on).",
     "say": ["open settings", "open git settings", "reload settings", "shut down Jarvis"],
     "setup": None},
]

NEEDS = {
    "offline": ("Works offline", "No key needed. Runs on this computer."),
    "groq": ("Needs Groq", "Needs a Groq key (free). Set it up in AI answers."),
    "phone": ("Needs phone", "Needs the Telegram setup. Set it up in Phone."),
}

# suggestions on Home: one from each kind of thing people do most
TRY = ["open YouTube", "what's the gold rate", "open my resume", "send this photo to my phone",
       "what's this error on my screen", "summarise this page", "what did i copy", "work mode",
       "remind me in 25 minutes to stretch"]


def search(query):
    """Features whose name, description or phrases contain every word of the query."""
    words = (query or "").lower().split()
    out = []
    for f in FEATURES:
        text = " ".join([f["name"], f["what"], NEEDS[f["needs"]][0], *f["say"]]).lower()
        if all(w in text for w in words):
            out.append(f)
    return out
