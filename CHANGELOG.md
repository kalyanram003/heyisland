# Changelog

What changed in each version of HeyIsland. Newest first. Versions follow [Semantic Versioning](https://semver.org/).

## Unreleased

### Added
- Voice command `like this video` sends a configured browser extension shortcut (`[browser].like_key`).
- A text REPL to try phrases without a microphone: `python repl.py` (dry run by default, `--live` to really run them) or `heyisland.py --repl`.
- A clipboard history pop-up: `show my clipboard` (or `what did i copy`, `open my clipboard`) opens a list above the clock. Click an item, or type to filter and press Enter, and it is pasted into the window you were in (with Ctrl+Shift+V in terminals). Esc or clicking elsewhere closes it.
- A demo GIF at the top of the README, and a 1-minute film attached to the 0.3.0 release.
- `[sounds]` settings: `enabled = false` mutes the tick, done, fail and alarm sounds, and `volume` (0.0 to 1.0) sets how loud they are.
- Natural reminder and timer phrasing such as `remind me tomorrow at 9`, `remind me at noon`, `remind me on Friday at 6 pm`, `remind me in an hour and a half`, and `set a timer for 1 minute 30 seconds`.
- Voice commands to lock the screen (`lock the screen` / `lock screen`) and open Downloads (`open my downloads`).
- Voice commands for media track info (`what's playing`) and minimizing all windows (`minimise all` / `minimize all`).
- Voice commands to take a screenshot (`take a screenshot`) and adjust screen brightness (`brightness up`, `brightness down`).
- "Open Hotstar in Chrome", "open YouTube in Brave", "search for … in Firefox": opens it in that browser and brings that browser to the front. "Switch to Brave" raises the browser window. Unknown sites in a named browser open the first search result.
- More sites by name (Hotstar, Netflix, Prime Video, Instagram, X, LinkedIn, Reddit, Amazon, Flipkart, ChatGPT), and misheard names snap to them ("you tube", "hot star").
- "Go to tab 2", "reopen tab", "undo", "exit full screen", "skip ahead two minutes", "lower the volume by 20", "set a 10 minute timer", "open documents" (and the other home folders), "open the terminal".
- A test that every phrase the app suggests is taken as a command.
- `tools/eval_speech.py`: measures speech recognition on recorded clips. `HEYISLAND_RECORD=1` saves what HeyIsland hears as test clips (off by default).
- Browse by voice in any browser: "close the current tab", "switch to the next tab", "go to the first/last tab", "new window", "private window", "zoom in/out", "reset zoom", "bookmark this page", "open history", "find pricing on this page", "full screen window". Add "in Chrome" / "in Brave" to bring that browser forward first ("close the current tab in Chrome").
- Control any app's window by voice, the one in front or by name: "minimise this window", "maximise Chrome", "restore the terminal", "bring back Chrome", "snap the terminal left", "move this window to the right", "close the terminal".
- `./install.sh --systemd` runs HeyIsland as a systemd user service instead of the autostart entry: it restarts on a crash and logs to `journalctl --user -u heyisland`. Running `./install.sh` without it switches back to autostart.

### Changed
- Better speech recognition of command phrases, measured with `tools/eval_speech.py` on 309 recorded clips that were not used for tuning (with and without a movie playing): 80% of phrases are transcribed exactly (was 65%), with less than half the word errors (13.8%, was 31.0%), at about the same speed. The accurate pass uses beam search, a prompt and hotwords with the names HeyIsland knows. The prompt no longer has "Hey, what's the time?" in it, which Whisper could write back on TV noise. Movie talk is transcribed more fully (19 of 60 movie-only clips came out starting with a command word, was 13), which only matters in the few seconds after "Hey Jarvis".
- A bare "Hey! What?" (heard in a film) is no longer taken as a question.
- A misheard "hey" ("A, open YouTube", "They open Hotstar") no longer drops the command before the accurate model hears it.
- Common mishearings of short commands are corrected ("boss" → pause, "next step" → next tab), and Whisper's repeats ("Mute Mute") are removed.

### Fixed
- "Hey, shut down Jarvis", "hey, weather in Delhi", "hey, lock the screen", "hey, minimise all", "hey, take a screenshot" and "hey, brightness up/down" (all suggested in the app) were ignored after "hey".
- "Switch to …" / "go to …" said "Switching to …" even when no such window was open. It now says so.
- Ubuntu (GNOME, Wayland): no more `gtk_widget_get_scale_factor: assertion 'GTK_IS_WIDGET (widget)' failed` every few seconds. The tray icon now uses AppIndicator there (`sudo apt install gir1.2-ayatanaappindicator3-0.1`), and none when the desktop has no tray.
- "Close the current tab" and "switch to the next tab" weren't recognised ("switch to the next tab" looked for a window called "next tab").
- "Close <app>" now finds the app by its window class too, and says so when it isn't open.

## 0.3.0 (17 December 2026)

### Added
- Send exactly what you mean to your phone: files selected in the file manager, the screenshot you just took, a message in your own words, or a typing box with attachments.
- Phone → laptop: anything you send your HeyIsland bot is saved in `~/Island Files`.
- A redesigned app: Home with a Get started list, a Features page (what each feature does, what it needs, what to say, search), a Phone page (status, recent things from your phone, step-by-step setup) and an AI answers page (Groq key, models under Advanced).
- Keyboard shortcuts (Alt+1…7, Ctrl+F, Ctrl+W), names for screen readers, and colours with good contrast on light and dark themes.
- `catalog.py`: one list of features for the app and the README; `tools/screenshots.py` renders the app with fake data.
- The app guide: `docs/app-guide.md`.

### Fixed
- An unexpected error in one command no longer stops HeyIsland listening.
- Reminders are saved all or nothing, so a crash mid-save can't empty them.
- A build or test run that times out is stopped completely, not only its shell.
- Copying an image no longer stops the clipboard history.
- The app now says when a phone bot wasn't saved yet.

### Faster
- The island's animation timer runs only while the island is on screen.
- The app reads settings and the log again only when they change.
- Files sent to the phone are streamed, not read into memory.

### Security and privacy
- A test fails if anything shaped like an API key or bot token is committed.
- `received.jsonl` and `app-errors.log` stop growing past about 1 MB.

## 0.2.0

- The HeyIsland app: tray icon, window with Home, History, What you can say, Settings and About.
- Files, clipboard history, screen and page questions, app and git helpers, editable settings.

## 0.1.0

- First public version: wake word, offline speech-to-text, laptop commands, answers from Groq, the island pop-up.
