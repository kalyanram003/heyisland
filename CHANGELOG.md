# Changelog

What changed in each version of HeyIsland. Newest first. Versions follow [Semantic Versioning](https://semver.org/).

## Unreleased

### Added
- A demo GIF at the top of the README, and a 1-minute film attached to the 0.3.0 release.
- `[sounds]` settings: `enabled = false` mutes the tick, done, fail and alarm sounds, and `volume` (0.0 to 1.0) sets how loud they are.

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
