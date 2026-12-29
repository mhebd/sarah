# Rules for AI agents

SARAH is an offline voice assistant that opens desktop apps on Linux. Read the [design](docs/specs/2026-12-27-sarah-mvp-design.md) and [SECURITY.md](SECURITY.md) before changing code.

## Scope

SARAH opens and closes apps, and moves, minimizes, maximizes and restores their windows. Do not add switching, typing, chat, web search, a window UI or other languages (beyond replies in Bangla) without the user's approval. A new reply needs its Bangla in `sarah/replies.py`; the tests check this. Work from the [build plan](docs/plans/2026-12-27-sarah-mvp-plan.md), task by task.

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
