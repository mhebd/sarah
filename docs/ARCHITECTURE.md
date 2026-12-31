# Architecture

Planned design for the MVP. Exact class and function signatures are in the [build plan](plans/2026-12-27-sarah-mvp-plan.md).

## Pipeline

```
mic 16 kHz -> wake match -> record until silence -> speech to text
                                                        |
   popup + voice <- launch <- match app <- parse command
```

Only the wake match runs all the time. Speech to text runs after a wake.

A wake is only a first guess. SARAH acts only if the transcribed words include "Sarah" and a command, so the wake match can be forgiving. Speech to text is given a few example commands as a hint; a list of installed app names was tried and made recognition worse.

## States

| State | Does | Leaves when |
|---|---|---|
| idle | compares incoming audio with the voiceprint; once a second announces ended timers and due reminders | a wake phrase matches |
| capturing | records the command, including audio already buffered. A note or reminder still being said at the time limit is recorded on, then read again whole | silence, a time limit, or about 5 s with no command; a long note or reminder, 2 s of quiet or 60 s |
| acting | transcribes, parses, launches, replies | the reply ends; audio heard meanwhile is discarded |
| dictating | after "take a note" alone: records the note, without her name, then transcribes it without the hint | 2 s of quiet, 60 s, or nothing said within 8 s |

## Modules

| Module | Job | Depends on |
|---|---|---|
| `sarah/__main__.py` | command line | all below |
| `sarah/assistant.py` | main loop and states | wake, speech to text, parsing, apps, feedback |
| `sarah/service.py` | installs the systemd unit | standard library |
| `sarah/config.py` | read `config.toml` | standard library |
| `sarah/audio.py` | microphone frames and a short rolling buffer | sounddevice |
| `sarah/wake.py` | wake detector behind one interface | openWakeWord speech embeddings |
| `sarah/enroll.py` | live training, writes the voiceprint | audio, wake |
| `sarah/stt.py` | command audio to text | faster-whisper |
| `sarah/intent.py` | text to a command: its kind, and a name, workspace, display, option or amount, or for a sum or reminder the words as heard; and the rule for corrections | numbers, sums, reminders, notes |
| `sarah/apps.py` | list, match and launch apps | `gi` (Gio), `gtk-launch` |
| `sarah/feedback.py` | popup, speech and the timer sound | `notify-send`, `spd-say`, `canberra-gtk-play` |
| `sarah/teach.py` | the button on a "Heard: ..." popup | `notify-send`, `setpriv` |
| `sarah/windows.py` | what to ask of the window extension | `gi` (Gio) |
| `sarah/outcome.py` | what an everyday action reports back, their D-Bus call, and opening with the default app | `gi` (Gio), `gio` |
| `sarah/sound.py` | volume and mute | `wpctl` |
| `sarah/media.py` | players, over MPRIS; reads only whether each is playing and can skip, and remembers which it paused | `gi` (Gio) |
| `sarah/desktop.py` | brightness, dark mode, do not disturb, screenshot, lock | `gi` (Gio), the desktop portal |
| `sarah/radios.py` | Wi-Fi and Bluetooth on and off | `gi` (Gio), NetworkManager, GNOME settings daemon |
| `sarah/timers.py` | timers, kept as end times in a file | standard library |
| `sarah/facts.py` | time, date, battery | `gi` (Gio), UPower |
| `sarah/battery.py` | reads the battery and decides when to warn that it is low | `gi` (Gio), UPower |
| `sarah/status.py` | how full the disk and memory are, and the computer's status in one reply | standard library (`/proc/meminfo`), facts |
| `sarah/folders.py` | your own folders | `gi` (GLib), `gio open` |
| `sarah/numbers.py` | spoken numbers and times of day | standard library |
| `sarah/sums.py` | the calculator, its own parser | numbers |
| `sarah/websites.py` | check, find and open the user's websites | `gio open` |
| `sarah/reminders.py` | read when, keep in a file, say what is due | numbers, config |
| `sarah/notes.py` | add to and open the notes file | folders, `gio open` |
| `sarah/routines.py` | the rules for a routine, when saved and when run | parsing, apps, folders, websites |

## What a heard phrase does

In this order: a routine whose phrase it is; a command of SARAH's own; a correction, which may lead to a routine; otherwise "Heard: ...". The steps of a routine are carried out one after another in the listening loop, with a stand-in for the replies that keeps only problems and answers for the end. After opening an app, a routine waits for its window if a later step acts on windows or changes the workspace. One routine waits at most 30 seconds in all for windows.
When nothing fits, a guess is made from sound (`sounds.py`, given the names SARAH knows now): sure, it is carried out with its usual reply; not sure, a popup asks "Did you mean: ...?" with a Yes button. Yes is handed from the popup's thread to the main loop, which carries it out when idle and only if it is still the newest question, under a minute old, and allowed by its switch again.

## Voice training

`python -m sarah train`:

1. Prompts for "Hey Sarah" about 8 times, then "Sarah" about 8 times.
2. Listens to about 30 s of ordinary talk or TV, to set the threshold above it.
3. Runs a live check of both phrases.

Each sample is turned into numbers by a ready-made speech model; the audio is then dropped. Live audio is compared with those numbers. The result is saved to `~/.config/sarah/voiceprint.npz`.

This is the least proven part. It is built and measured early. If it misses the targets, the fallback is a detector that transcribes speech and looks for "Sarah" at the start, behind the same interface.

## Opening apps

Apps come from `Gio.AppInfo.get_all()`, skipping hidden entries. The spoken name is checked against aliases and app names as said, then again without "app" or "desktop", then fuzzy-matched. A weak match, or one that fits several apps, launches nothing. Launching uses `gtk-launch <desktop id>` with an argument list.

On GNOME Wayland, asking for an app that is already open may only show an "is ready" notice or open a second window. The MVP does not try to change that.

## Failure handling

| Situation | Behaviour |
|---|---|
| No voiceprint | popup asking to run training |
| Window extension missing, or screen locked | apps still open; SARAH says she cannot control windows |
| Window still there 3 s after "close" | SARAH says it is still open and may be asking something |
| No second display | SARAH says so, and still uses a workspace asked for |
| Wake phrase, then nothing | back to idle after about 5 s |
| "Sarah" not in the words | nothing happens (`--explain` shows a popup) |
| Not a command, or "go to" something that is no app, and no correction for it | popup showing what was heard, no voice |
| A correction in the file that may not be used (edited by hand) | it is passed over; SARAH runs as usual |
| App not found | SARAH says so, launches nothing |
| Damaged user settings (`~/.config/sarah/config.toml`, which overrides `config.toml` key by key) | popup naming the file; no restart |
| Microphone or model failure | popup with the reason; the service restarts, and gives up after 5 failures in 5 minutes |
| Damaged config or voiceprint | popup saying what to do; no restart |
| A second SARAH is started | it says one is already running and stops |

## Running

A systemd user service, `sarah.service`, started with the graphical session. `KillMode=process` keeps apps SARAH opened running when it restarts.

## Technology

Python 3.12 in a virtualenv with `--system-site-packages`; openWakeWord (installed with `--no-deps` on 3.12) with ONNX Runtime; faster-whisper `base.en` int8 on the CPU; systemd. Mic capture may need the `libportaudio2` system package.

Reasons for each choice are in [DECISIONS.md](DECISIONS.md).

## Settings window and voices

The window is a separate program; SARAH does not need it to run. It writes `~/.config/sarah/config.toml`, which overrides `config.toml`, and restarts `sarah.service` so the change is read.

| Module | Job |
|---|---|
| `settings_window.py` | draws the window and forwards; no rules of its own. A second launch reaches the first one's window, and `--teach=TEXT` opens the add-correction dialog in it, unless a dialog or a retraining is in the way. GNOME lets no program raise its own window from the background, so for `--teach` with the window already open the window asks SARAH's extension to switch to it |
| `settings_model.py` | what the window shows and saves; the restart delay |
| `examples.py` | an example of every command, shown by the "Commands" button; a test parses each one |
| `service.py` | the login service, menu entry, listening lock and ready marker |
| `trainer.py` | retraining that keeps the old voice until the new one is accepted |
| `voices.py`, `speech.py` | the Piper voices, five English and four Bangla (one shared model): download once, speak from memory |
| `replies.py` | the Bangla for every reply; the rest of the code writes replies in English, and `feedback.py` translates |
| `sounds.py` | a misheard command, matched by sound with the commands it could be, as a `Guess`: the command as text and whether sure; no model, no network | standard library |
| `tasks.py` | what can be switched on and off |

Each deliberate start or restart first clears systemd's start limit, which would otherwise refuse a sixth start within five minutes.

## Tray icon

`tray.py` starts `python -m sarah tray` (`tray_icon.py`, GTK 3, as GTK 3 and the window's GTK 4 cannot share a process). The child reports on stdout whether the icon is showing and when "Turn SARAH off" is chosen, and ends when its stdin closes. `listener.py` holds the microphone, opening it again when the label that hides the desktop's icon should change. "Turn SARAH off" ends SARAH with exit code 0, so the service does not restart her.

## Package

`deb/build_deb.py` packs `sarah/`, `config.toml` and the needed libraries from the virtualenv into `/opt/sarah`, with its own small virtualenv that uses the system's Python 3.12. It reads the library list from the requirements files and stops if one comes from the system without a known apt package. openWakeWord's three support files go in too, as their folder is read-only once installed. Speech models, voices and voice data are never packaged, and the package has no install scripts.

## Workspaces and displays

Wayland lets no ordinary program move another's windows, so `extension/` is a small GNOME Shell extension that lists, moves, resizes, switches to, closes, minimizes, maximizes and restores them, and changes workspace, over D-Bus. All choices are made in `windows.py`: which window, waiting up to 15 s for the new window of an app just opened (3 s before reusing an open one), and what to tell the user. `extension.py` switches on the extension and, from a source folder, copies it to the user's own extensions, which GNOME prefers; the `.deb` installs it system-wide. To try the extension without touching your session, run `gnome-shell --headless --virtual-monitor 1280x720 --virtual-monitor 1024x768` inside `dbus-run-session` with throwaway `HOME` and `XDG_*` folders.

## Everyday commands

`intent.py` matches the whole of what was said against a table of forms; only an app's name is left open. `assistant.py` checks the command's switch and calls the action, which it is given from outside (`Actions`), so tests pass fakes. Each action answers with an `Outcome`: whether it worked, and what to say.

Timers have no threads. While idle, the assistant looks about once a second of audio for ones that have ended, says so, plays a sound, and drops what the microphone picked up meanwhile. Every settings change restarts SARAH, so the end times are kept in a file in the runtime folder.

The low battery warning is said from the same place as timers and reminders, with one sound for all that are due. The battery is looked at once a minute while idle, with a D-Bus call that gives up after half a second; the microphone's frames wait in their queue meanwhile and none is lost. `battery.py` remembers which levels have been said, and only in memory, so a restart with a low battery says it again.

A folder is opened instead of an app when its name is said with "folder", or when no app or nickname is exactly that name.

## Corrections

The `[corrections]` table of the settings file maps a phrase SARAH mishears to the command meant. Only when what was heard is no command does `assistant.py` look for it: the whole phrase after the name, in one normal form made by the parser's own functions, so capitals, punctuation and "please" do not count. The command it leads to is carried out as if it had been said, and is not looked up again. `correction` in `intent.py` is the one rule for what may be taught, used when saving and again when using: the phrase must not be empty or a command already, and what it leads to must be a command and never a close.

A "Heard: ..." popup has a "Teach" button. `notify-send --action` does not return until the popup is closed or the button pressed, so `teach.py` starts it and waits in a thread; the listening never waits. Only the newest has a live button, none waits more than 10 minutes, and `setpriv --pdeathsig` makes the kernel end it with SARAH, as systemd stops only her main process. It is ended with an interrupt, on which `notify-send` takes its popup away, so none is left with a button that does nothing. If `notify-send` is too old for buttons, the plain popup is shown. The button starts `python -m sarah settings --teach=TEXT` with SARAH's own Python, from her own folder, so it works from the source folder and the package alike.
A "Did you mean: ..." popup has the same Teach button, and a "Yes" button, which the popup's thread calls back with (`TeachButton.show(..., yes=...)`). That callback only puts the question in a queue; the listening loop takes it up in `feed`. Such a popup waits one minute (`ANSWER_S`, shared with the assistant), and is taken away when a newer command comes.
