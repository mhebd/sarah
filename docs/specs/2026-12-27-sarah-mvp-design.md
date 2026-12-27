# SARAH: project setup and MVP design

## Context
The user wants a smart assistant for their PC, named SARAH. The first version only opens applications by voice, e.g. "Sarah, open Claude desktop". The project folder name ("Smart Automated Resource & Assistant Hub") suggests it will grow later (my reading). The user asked for the project to be set up professionally (AGENTS, PRD, architecture, security and similar documents), with docs and plans in a separate folder, and this design as the MVP.

## What happens after approval
This round produces documents and a build plan only. **No application code, installs or downloads.** It ends with the user reviewing them.

1. `git init`, create the layout below, write the documents.
2. Write the step-by-step MVP build plan (superpowers:writing-plans) into `docs/plans/`.
3. First local commit of these files. Nothing is pushed.

```
README.md              what SARAH is, status, setup, links into docs/
AGENTS.md              rules for AI agents: scope, layout, commands, conventions, testing, what never to do
CLAUDE.md              imports AGENTS.md
SECURITY.md            threat model and rules (below)
CONTRIBUTING.md        how to set up, test, commit and record decisions
CHANGELOG.md           starts with an Unreleased section
.gitignore             venv, models, voiceprint, audio files
docs/
  PRD.md               problem, user, MVP scope, non-goals, user stories, success measures
  ARCHITECTURE.md      pipeline, modules and interfaces, states, enrollment, failure handling, tech choices
  ROADMAP.md           MVP milestones; later ideas, marked unconfirmed
  TESTING.md           automated and live tests, acceptance targets
  DECISIONS.md         what was chosen, what was rejected, and why
  specs/2026-12-27-sarah-mvp-design.md    this design
  plans/2026-12-27-sarah-mvp-plan.md      the build plan
```

No LICENSE file: choosing a licence is the user's decision, to be made if the project is ever shared.

**SECURITY.md covers:** the always-listening mic; no audio saved or sent; no network use while running (models downloaded once); only desktop-menu apps launched, never a shell command; the voiceprint is voice-derived data, stored readable by the user only and deletable; heard text is shown in popups but not logged; someone else's voice or a recording could trigger it, with the damage limited to opening an app; pinned dependencies.

**ROADMAP.md later ideas (unconfirmed):** close or switch apps (needs a GNOME add-on), more commands, a more natural voice, a local assistant using Ollama.

# MVP design: voice-activated app launcher

## Goals
- Saying "Hey Sarah, open <app>" or "Sarah, open <app>" opens that app, hands-free, offline.
- SARAH learns the user's voice in a live session, like setting up a phone voice assistant: say the phrase a few times, and it works straight away.
- SARAH replies by voice ("Opening Claude") and shows a popup. It runs in the background and starts at login.
- New commands can be added later without reworking the audio pipeline.

## Non-goals (v1)
Closing, switching or typing into apps. **Bringing an already-open app to the front** (the user's choice; GNOME Wayland may only show an "is ready" notice or open a second window). Web search, chat or an LLM, a window UI, languages other than English.

## Anti-goals
- Running arbitrary shell commands from speech. Only apps in the desktop app list can be launched.
- Saving voice recordings, or sending audio off the PC.
- Opening apps by accident from TV or conversation.

## Constraints
- Linux with GNOME on Wayland. Speech runs on the CPU; no graphics card.
- Python 3.12; `gtk-launch`, `notify-send`, `spd-say` and PipeWire.

## Approaches to hearing the name
1. Transcribe all speech with Whisper and look for "Sarah" at the start. No setup, but more CPU and delay. **Kept as the fallback.**
2. Train a wake-word model in Google Colab. Needs a training run and a fragile community notebook. Dropped: the user wants instant training.
3. **Chosen: live voice enrollment.** A ready-made speech model turns each spoken sample into numbers; SARAH compares live audio against the user's samples. Instant and local. Likely less accurate than a phone assistant, especially in noise, and tuned to one voice.
4. Cloud speech service: rejected (my call), audio leaves the PC.

## Design
Flow: mic (16 kHz) -> wake match -> record until silence (voice activity detection) -> faster-whisper -> parse -> match app -> launch -> popup + voice.

**Enrollment** (`python -m sarah train`, re-run any time):
1. SARAH prompts for "Hey Sarah" about 8 times, then "Sarah" about 8 times.
2. The user talks normally, or plays TV, for about 30 s, so the threshold can be set above ordinary speech.
3. A quick live test shows whether each phrase is recognised.
Audio stays in memory and is discarded. Only the derived numbers are saved (`~/.config/sarah/voiceprint.npz`).

| File | Job |
|---|---|
| `sarah/__main__.py` | main loop: idle -> capturing -> acting |
| `sarah/audio.py` | mic capture with a short rolling buffer, so a command said in one breath is not clipped |
| `sarah/wake.py` | wake detector behind one small interface (swappable, so the fallback fits) |
| `sarah/enroll.py` | the live training session |
| `sarah/stt.py` | faster-whisper `base.en`, int8, CPU; installed app names passed as hints |
| `sarah/intent.py` | strip the wake phrase, accept "open / launch / start <app>", drop "please", "app", "desktop" |
| `sarah/apps.py` | list apps with `Gio.AppInfo.get_all()` (skip hidden), fuzzy match, launch with `gtk-launch <id>` as an argument list |
| `sarah/feedback.py` | `notify-send` and `spd-say --wait`; ignore the mic while speaking |
| `config.toml` | wake threshold, voice on/off, aliases (e.g. "vs code", "browser") |
| `sarah.service` | systemd user service; `systemctl --user stop sarah` turns it off |
| `tests/` | intent parsing, app matching, pipeline fed synthetic speech |

Behaviour:
- Wake phrase with no command: wait about 5 s, then go back to idle.
- App not found or match too weak: say so, launch nothing.
- Speech that is not an "open" command: popup showing what was heard, no voice.
- No voiceprint yet: popup asking to run training.
- Mic or model failure: popup with the reason; the service restarts on failure.
- Apps with no menu entry are not found until a desktop entry is added.

Setup: a virtualenv with `--system-site-packages` (for `gi`). The speech model for matching is openWakeWord's (needs a `--no-deps` install on Python 3.12, with ONNX runtime). Mic capture may need the system package `libportaudio2` (the user runs the `sudo` command).

## Build order
1. App matching and launching from typed text, with tests.
2. Mic, enrollment and wake matching. **Measure here first**, since it is the riskiest part. If it misses the targets, switch to approach 1 and tell the user.
3. Speech-to-text and the full flow.
4. Voice, popup and autostart.

## Verification
**This round:** every file in the layout exists; links between them resolve; the documents agree with this design and each other; `git status` is clean after the commit.

**MVP (targets are my proposal):**
- `pytest` passes.
- Training session takes under 2 minutes and works right after.
- Live: "Hey Sarah, open Claude desktop" works at least 9 of 10 times, with a response in about 2 s. Plain "Sarah" is kept on only if it also meets this and the next line.
- One hour with TV or music playing: at most 1 false wake, and no app opens.
- After logout and login, SARAH is listening.
- With Claude closed, the command opens it. With it already open, no error.

## Left to the builder
Matching method and library (embedding comparison), VAD library, fuzzy-match library and threshold, audio library, silence timeout, popup wording.
