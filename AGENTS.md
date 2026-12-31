# Rules for AI agents

SARAH is an offline voice assistant for the Linux desktop. Read the [design](docs/specs/2026-12-27-sarah-mvp-design.md) and [SECURITY.md](SECURITY.md) before changing code.

## Scope

SARAH opens apps and your own folders, closes apps, arranges and switches their windows and workspaces, changes volume, media players, brightness, dark mode and do not disturb, turns Wi-Fi and Bluetooth on and off, takes a screenshot, locks the screen, tells the time, date and battery, how full the disk and memory are, warns of a low battery, and runs timers. She also opens websites from the user's own list, runs the user's routines, keeps reminders, takes notes and works out sums. When a command is misheard, she may guess it by sound, carry it out when sure, and otherwise ask first. Do not add typing, chat, web search, shutting down, restarting or sleeping, windows of her own beyond SARAH Settings, or other languages (beyond replies in Bangla) without the user's approval. A new reply needs its Bangla in `sarah/replies.py`; the tests check this. Work from the [build plan](docs/plans/2026-12-27-sarah-mvp-plan.md), task by task.

## Layout

```
sarah/       application package, one job per module (see docs/ARCHITECTURE.md)
tests/       pytest tests
extension/   GNOME Shell extension that controls windows
deb/         builds the .deb package
docs/        product, design and planning documents
config.toml  user-adjustable settings
```

## Never

- Run a shell command built from speech or text. Launch only apps from the desktop app list, with an argument list (`shell=False`).
- Write captured audio to disk or send it anywhere.
- Add network calls to the running assistant.
- Log transcripts or voiceprint values.
- Commit models, voiceprints, audio files or the virtualenv.
- Run `sudo`. Give the user the command instead.

## Conventions

- Python 3.12. Type hints on public functions.
- Keep audio, wake, speech-to-text, parsing, app and feedback code apart, so each can be tested without the others.
- Tests must not need a microphone, launch a real app or use the network.
- Write the failing test first, then the code.
- Pin dependency versions.
- Small commits with one purpose.

## Testing

Run `pytest` before claiming a task is done. Changes to listening behaviour also need the live checks in [docs/TESTING.md](docs/TESTING.md), which only the user can do.

## Keeping documents true

When behaviour changes, update the affected document in the same commit, add a line to [CHANGELOG.md](CHANGELOG.md), and record any real choice in [docs/DECISIONS.md](docs/DECISIONS.md).
