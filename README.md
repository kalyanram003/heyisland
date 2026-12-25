<p align="center"><img src="icons/heyisland.svg" width="96" alt="HeyIsland icon"></p>

# HeyIsland

[![CI](https://github.com/kalyanram003/heyisland/actions/workflows/ci.yml/badge.svg)](https://github.com/kalyanram003/heyisland/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Good first issues](https://img.shields.io/github/issues/kalyanram003/heyisland/good%20first%20issue?label=good%20first%20issues&color=7057ff)](https://github.com/kalyanram003/heyisland/labels/good%20first%20issue)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

**A private, always-listening voice assistant for the Linux desktop.** Say *"hey, open YouTube"* or *"hey, what's the gold rate?"* and the answer grows out of your taskbar clock in a small island-shaped pop-up.

<p align="center"><a href="https://github.com/kalyanram003/heyisland/releases/download/v0.3.0/heyisland-film.mp4"><img src="assets/demo.gif" width="800" alt="HeyIsland demo: you say hey, pause, then hey, open YouTube, then hey, explain black holes, and each answer grows out of the taskbar clock"></a></p>
<p align="center"><a href="https://github.com/kalyanram003/heyisland/releases/download/v0.3.0/heyisland-film.mp4"><b>Watch the 1-minute film (with music)</b></a></p>

![Answer in the island](assets/answer.png)

- **Talks like you do.** Start any sentence with **"hey"**: *"hey, pause"*, *"hey, scroll down"*, *"hey, work mode"*. "Hey Jarvis" and "Hey Island" also work. Everything else you say is ignored.
- **Private by design.** Listening, speech detection and speech-to-text run **on your computer**. Audio is never recorded or sent anywhere. Sentences that don't start with "hey" are dropped without being logged. Your screen and pages are only sent when you ask about them ([details](#what-leaves-your-computer)).
- **Helps with real work.** Opens your files, remembers your last 5 copies, explains the error on your screen, summarises the page you're reading, tells you what's on port 8080, starts your app and writes your commit messages.
- **A real app.** A window with your status, microphone level, history, everything you can say and all settings, plus a tray icon that always comes with it.
- **No local LLM needed.** Questions go to [Groq](https://console.groq.com)'s free API, including live web search for scores, prices and news.
- **Light.** About 1.5 GB RAM and a few percent CPU while idle. No GPU needed.

## What you can say

Every feature, what it needs and what to say. Start with "hey" ("hey island" and "hey jarvis" work too) and use your own words. The app's **Features** page shows the same list, with search.

<!-- features:start -->
| Feature | Needs | What it does | Say |
|---|---|---|---|
| **Music and video** | Works offline | Control whatever is playing, in any app or browser tab. | "hey, …" then "pause", "play", "next", "skip 30 seconds", "volume up", "set volume to 40", "mute", "full screen", "what's playing" |
| **Browser and YouTube** | Works offline | Open sites in any browser, search, move around and close tabs, zoom, bookmark, find on the page, play any song or video on YouTube and download videos. Add "in Chrome" or "in Brave" to use that browser. To like a video, focus the browser and set like_key in [browser] to an extension's Like shortcut. | "hey, …" then "open YouTube", "open YouTube in Brave", "play lofi music", "search for weather in Hyderabad", "scroll down", "new tab", "close the current tab", "switch to the next tab in Chrome", "go back", "zoom in", "find pricing on this page", "download this video", "like this video" |
| **Apps and windows** | Works offline | Open, switch to, minimise, maximise, restore, snap and close apps by name (or the window in front), open Downloads, lock the screen, minimise all windows, take a screenshot and change the brightness. | "hey, …" then "open terminal", "open calculator", "open my downloads", "lock the screen", "minimise all", "take a screenshot", "brightness up", "brightness down", "switch to Firefox", "minimise this window", "maximise Chrome", "snap the terminal left", "bring back Chrome", "close Spotify" |
| **Questions and live answers** | Needs Groq | Ask anything. Live things like scores, prices and news are searched on the web. Exchange rates, weather and the time work without a key. | "hey, …" then "what's the gold rate", "what's India's score", "explain black holes", "what's the dollar rate", "weather in Delhi", "what time is it" |
| **Selected text** | Needs Groq | Select text anywhere, then explain, summarise, fix, shorten, translate or reply to it. The result is copied, ready to paste. | "hey, …" then "explain this", "summarize this", "fix the grammar", "make this shorter", "translate this to Telugu", "reply to this", "paste it" |
| **Questions about your screen** | Needs Groq | Ask about the window in front (or the whole screen). It takes a screenshot only when you ask. | "hey, …" then "what's this error on my screen", "explain what's on my screen", "what's on my whole screen" |
| **Read a web page** | Needs Groq | Summarise the page open in your browser, or ask about it. | "hey, …" then "summarise this page", "what's this article about", "what does this page say about pricing" |
| **Find and open files** | Works offline | Find files by a word in their name, even misspelled. Searches your usual folders, on this computer only. | "hey, …" then "open my resume", "find my invoice", "open the second one", "where is my budget spreadsheet", "open the latest download", "open my last screenshot" |
| **Clipboard history** | Works offline | Remembers your last few copies, in memory only (never saved, passwords skipped). "Show my clipboard" opens a list above the clock: click one, or type to filter and press Enter, to paste it. | "hey, …" then "show my clipboard", "what did i copy", "paste the second one", "paste the link i copied", "clear my clipboard history" |
| **Routines** | Works offline | One phrase runs several steps: open apps and sites, set the volume, pause music. | "hey, …" then "work mode", "start my day", "movie mode", "normal mode" |
| **Build and test** | Works offline | Run your project's tests and builds in the background and hear a short result. | "hey, …" then "project my-api", "run the tests", "build", "git status", "what changed", "show the output" |
| **App helper** | Works offline | Check ports, start, stop and restart your app, and find the last error in its log. Explaining the error needs a Groq key. | "hey, …" then "is port 8080 free", "what's on port 3000", "free port 8080", "start the app", "is my app running", "explain the last error" |
| **Git helper** | Needs Groq | Write commit messages and pull request descriptions, review your changes. It never pushes. | "hey, …" then "write a commit message", "review my changes", "write a pr description", "which branch", "what did i do today" |
| **Reminders and timers** | Works offline | Reminders pop up on the laptop, and on your phone too if it's set up. | "hey, …" then "remind me in 25 minutes to stretch", "remind me at 5:30 pm to call mom", "set a timer for 10 minutes", "what are my reminders", "cancel all reminders" |
| **Notes** | Works offline | Quick notes by voice, kept in a file on this computer. | "hey, …" then "note: ask about the deadline", "read my notes", "open my notes", "send my notes to my phone" |
| **Send to your phone** | Needs phone | Send what you selected (files or text), the screenshot you just took, any file, or a message in your own words. "Send a message to my phone" opens a box to type it. | "hey, …" then "send this photo to my phone", "send these files to my phone", "send this screenshot to my phone", "send my resume to my phone", "message my phone I'll be late", "send a message to my phone", "send this photo to my phone saying look at this", "send the link to my phone" |
| **Receive from your phone** | Needs phone | Send your HeyIsland bot text, links, photos, videos or files. They're saved in Island Files, text is copied, and you get a pop-up. | "hey, …" then "open island files", "what did i get from my phone", "open the last photo from my phone", "copy the last link from my phone" |
| **HeyIsland itself** | Works offline | Open settings by voice, or turn HeyIsland off (the tray icon or Super+J turns it back on). | "hey, …" then "open settings", "open git settings", "reload settings", "shut down Jarvis" |
<!-- features:end -->

**Sending exactly what you mean to your phone:** select photos or files in the file manager and say "hey, send this photo to my phone" (add "saying …" for a caption). "Send this screenshot to my phone" sends the one you just took, saved or copied. "Message my phone I'll be late" sends your words as you said them, and "send a message to my phone" opens a box to type the message and attach files.

**Receiving from your phone:** anything you send your HeyIsland bot is saved in **~/Island Files** (Photos, Videos, Voice, Files and Messages.md), text and links are copied to your clipboard, and a pop-up tells you.

**Sounds:** a tick means it heard you, two rising ticks mean done, and a low tone means it couldn't.
**Island:** ![Listening](assets/listening.png) shows when it's listening, thinking, done, or answering. Click it to close.

## Install

Tested on Linux Mint 22 / Xfce. **Needs an X11 session** (Wayland isn't supported yet: typing keys, reading the active window and screenshots use X11 tools). The island and tray icon need GTK 3 and XApp.

```sh
sudo apt install xdotool wmctrl playerctl xclip scrot pulseaudio-utils libnotify-bin libportaudio2 python3-gi gir1.2-xapp-1.0
git clone https://github.com/kalyanram003/heyisland.git ~/heyisland
cd ~/heyisland && ./install.sh
```

To run HeyIsland as a **systemd user service** instead of XDG autostart (restarts on failure and keeps logs in `journalctl --user -u heyisland`):

```sh
./install.sh --systemd
```

The installer creates a Python 3.12 environment (it uses [uv](https://docs.astral.sh/uv/) if you have it), downloads the speech models (about 650 MB), adds **HeyIsland to your app menu** with its icon, starts the tray icon at login and binds **Super+J** to turn HeyIsland on or off.

Then open **HeyIsland** from your app menu. **Home** shows a **Get started** list, with a button for each step:

1. **AI answers** (optional: questions, web search, screen and page questions): press *Get a free key*, paste it, *Test*, *Save key*. With a paid Groq plan, choose bigger models under *Advanced*; *Test* lists every model your key can use.
2. **Phone** (optional, Telegram): the page walks you through it: create a bot with @BotFather, paste its token, message your bot, *Find my chat*, *Send a test message*, *Save*.

HeyIsland already controls your laptop without any key. Keys are saved only in `~/.config/heyisland/secrets.env` (private to you) and are only sent to the service they belong to. You can also write them there yourself:

```sh
GROQ_API_KEY=gsk_...        # free at https://console.groq.com/keys
TELEGRAM_BOT_TOKEN=...      # optional, from @BotFather
TELEGRAM_CHAT_ID=...        # optional, your Telegram chat id
```

To open it from a terminal: `/usr/bin/python3 ~/heyisland/app.py &`.

## The app

![The HeyIsland app: Home](assets/app.png)

| Page | What's there |
|---|---|
| Home | The on/off switch, a **Get started** list (microphone, AI answers, phone) with a one-click fix for each, things to try, and recent commands |
| Features | Every feature: what it does, whether it **works offline** or **needs Groq** or **needs the phone**, what to say, and a button to its settings. Search with Ctrl+F |
| Phone | Sending and receiving status, the last things from your phone (Open or Copy), what to say, and the step-by-step setup |
| AI answers | Your Groq key (test, save, swap in a paid key), and under **Advanced**, the models |
| History | What HeyIsland heard and did since it started (speech without "hey" is never logged) |
| Settings | Every option as a text field, switch or list |
| About | Privacy, keyboard shortcuts, licenses, links |

| Features | Phone |
|---|---|
| ![Features page](assets/features.png) | ![Phone page](assets/phone.png) |

**Keyboard:** Alt+1 … Alt+7 open the pages, Ctrl+F searches features, Ctrl+W closes the window, and Tab, the arrow keys and Space reach every button. Switches and fields have names for screen readers. Colours follow your light or dark theme, and every status also has a ✓ or ! so it never relies on colour alone. More in the [app guide](docs/app-guide.md).

Only one copy runs. Closing the window keeps the tray icon; **Quit HeyIsland** in the tray menu stops everything.

## Turning it on and off

- **Tray icon:** the island with a blue wave means listening; grey with a slash means off. Left click toggles; right click opens the app, settings, history or quits.
- **The switch** on the app's Home page.
- **Super+J** toggles it from anywhere.
- **"hey, shut down Jarvis"** turns it off by voice.

Off really means off: the microphone is closed and the memory is freed. Your choice is remembered after a restart. However HeyIsland is started (app menu, Super+J, `start.sh`, login), the tray icon comes with it.

## Settings

Everything personal lives in `~/.config/heyisland/`, never in this folder:

| File | What |
|---|---|
| `config.toml` | Your name, country and currency, browser, sites, apps, **routines**, **dev commands**, models, app and git helpers, files, clipboard, screen, pages, phone. See [config.example.toml](config.example.toml). |
| `config.toml.bak` | The previous settings, kept each time the settings window saves |
| `app.log` | Output of the app started with "hey, start the app" |
| `secrets.env` | Your keys (chmod 600) |
| `notes.md`, `reminders.json` | Your notes and reminders |
| `heyisland.log`, `last_run.log` | Local logs |

**Settings window:** tray menu → *Open settings*, or say **"hey, open settings"** ("hey, open git settings" jumps to that page). Every option is a text field, switch or list, with the explanation from [config.example.toml](config.example.toml) under it. Saving keeps the old file as `config.toml.bak`, and HeyIsland picks the change up on your next command. You can still edit the file by hand ("hey, open the settings file") and say **"hey, reload settings"**.

**Routine example:**

```toml
[routines.study]
say = ["study mode", "focus mode"]
open_urls = ["https://notion.so", "https://www.youtube.com/watch?v=jfKfPfyJRdk"]
open_apps = ["code"]
close_apps = ["Discord"]
volume = 25
do_not_disturb = true
```

## What leaves your computer

| What | Where | When |
|---|---|---|
| The text of a question | Groq | Only questions that aren't laptop commands |
| Selected text | Groq | Only when you ask "explain this", "fix the grammar", etc. |
| Your git diff, or the last error | Groq | Only for "write a commit message", "review my changes", "explain the last error" |
| A screenshot of the window in front | Groq | Only when you ask about your screen. Deleted right after. |
| The text of the open web page | Groq | Only when you ask to summarise or ask about the page |
| Search query | YouTube | "play ... on YouTube" |
| Currency pair, city | open.er-api.com, wttr.in | Exchange rate and weather questions |
| Your message | Telegram | "send ... to my phone", reminders, long builds |
| A screenshot or a file you name | Telegram | Only "send a screenshot / my … to my phone" |
| Your key, to check it | Groq, Telegram | Only when you press Test, Check token, Find my chat or Send a test message in the app |

Never sent: audio, anything you say without "hey", your clipboard history, and your screen or files unless you ask to send or ask about them. Things you send from your phone come to your laptop through Telegram, from your own bot.

## Free Groq limits

Per model on the free plan (checked December 2026): 10 requests per minute, 100 requests per day, 8,000 tokens per minute and 200,000 tokens per day. They refill continuously (about 1 request every 14 minutes) and there is no monthly cap. Laptop commands, exchange rates and weather don't use Groq at all. Normal questions use `qwen/qwen3.8-27b`, and live questions use `openai/gpt-oss-120b` with Groq's built-in browser search, falling back to `gpt-oss-20b`.

**Paid plan or other models:** put your paid key in the app (**AI answers**) and choose the models under *Advanced*, or set `[models]` in `config.toml`. Web search needs a model with Groq's browser search (the gpt-oss models) and screen questions need one that reads images.

## How it works

```
mic ─▶ Silero VAD ─▶ sentence ─▶ Whisper base.en ─▶ starts with "hey"? ──no──▶ dropped
          │                                             │ yes
openWakeWord "hey jarvis" ─▶ island: Listening          ▼
                                              Whisper small.en (accurate)
                                                        │
      features (routines, screen and page, selection, dev, app and git, reminders,
                notes, clipboard, files, phone)
                                     ▼ not matched
                    commands (media, browser, apps, YouTube)  ─ instant, offline
                                     ▼ not matched
                    brain: rates / weather / Groq (+ web search) ─▶ island answer
```

| File | Job |
|---|---|
| `heyisland.py` | Microphone, wake word, speech-to-text, main loop |
| `triggers.py` | Which sentences count ("hey …") |
| `commands.py` | Instant offline commands |
| `features.py` | Routes add-on commands; routines, selected text, dev commands, reminders, notes, phone |
| `files.py` | Find and open files by voice |
| `clipboard.py` | Clipboard history (memory only) |
| `look.py` | Questions about your screen and the open web page |
| `devtools.py` | App helper (ports, start/stop, last exception) and git helper |
| `brain.py` | Answers: exchange rates, weather, Groq, web search |
| `island.py` | The island pop-up that grows out of the taskbar clock (GTK 3, system Python) |
| `app.py` | The HeyIsland app: tray icon and window (GTK 3, system Python, one copy at a time) |
| `control.py` | Start, stop and check HeyIsland; reads the history from the log |
| `compose.py` | The box to type a message for your phone (and attach files) |
| `phonelink.py` | Phone → laptop: receives from your bot and saves into Island Files |
| `connect.py` | Checks for the AI answers and Phone pages: Groq key and models, Telegram bot, chat and test message |
| `toggle.py` | Super+J (`--toggle`); kept for old autostart entries |
| `settings_ui.py` | The settings pages (shown in the app, or on their own) |
| `icons/` | App icon and tray icons (SVG) |
| `settings.py` | Paths, settings and keys |

## Troubleshooting

- **It never reacts:** check the app says **Listening** (or the tray icon shows the blue wave), and keep your microphone input around 30–40%. Higher levels distort speech, which the wake word can't recognise. The log (HeyIsland app → History → Open the log file) shows a wake score for each try.
- **Island in the wrong place:** change `[island] clock_offset_from_right` in your config.
- **Wakes up on its own:** start it with `HEYISLAND_WAKE_THRESHOLD=0.7`.
- **"Couldn't take a screenshot":** install `scrot` (`sudo apt install scrot`).
- **"Keep the browser in front":** page questions read the browser window that is in front, so ask while you're on that page.
- **App or git helper says "No project set":** say "hey, project <name>"; projects are looked up in `[dev] project_roots`.
- **Paste doesn't work in a terminal:** terminals paste with Ctrl+Shift+V; "paste the second one" puts the item on the clipboard, so press Ctrl+Shift+V yourself.
- **A button in the app seems to do nothing:** look in `~/.config/heyisland/app-errors.log`.
- **Phone → laptop says the bot comes from another program:** receiving needs a bot only HeyIsland uses. In Telegram, @BotFather → /newbot, then save the new token on the app's **Phone** page. Sending can keep using any bot.
- **Settings window changes not used:** HeyIsland reloads after its next command; if the file has an error, the window shows it and nothing is saved.

## Contributing

Contributions are welcome, especially support for more desktops (GNOME, KDE, Wayland). Start with an issue labelled [good first issue](https://github.com/kalyanram003/heyisland/labels/good%20first%20issue), and read [CONTRIBUTING.md](CONTRIBUTING.md) for the privacy, safety and style rules every change follows. Please be kind: see the [Code of Conduct](CODE_OF_CONDUCT.md). Report security problems privately: [SECURITY.md](SECURITY.md).

## License

MIT. Speech models are downloaded at install time and keep their own licenses: [openWakeWord](https://github.com/dscripka/openWakeWord) (Apache 2.0 code, CC BY-NC-SA 4.0 pre-trained models), [Silero VAD](https://github.com/snakers4/silero-vad) (MIT), and [Whisper](https://github.com/openai/whisper) via [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT).

**About the wake word model:** the "hey jarvis" model that `install.sh` downloads from openWakeWord is licensed CC BY-NC-SA 4.0, which means **non-commercial use only**. HeyIsland doesn't ship it in this repository; it's downloaded on your computer. Personal use is fine. If you build something commercial on HeyIsland, train your own wake word model (openWakeWord shows how) and use it instead.
