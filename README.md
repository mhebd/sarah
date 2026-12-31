# S.A.R.A.H: Smart Automated Resource & Assistant Hub

SARAH is a voice assistant for a Linux PC. Say **"Hey Sarah, open Claude desktop"** and the app opens. It listens and works on your own computer, with no cloud service.

## Status

In development. Opening apps from typed text, command parsing, voice training, the spoken "open an app" command, a settings window and a tray icon are built. It starts at login once the service is installed.

## What the MVP does

- Learns your voice in a short live training session, with no saved recordings.
- Wakes on "Hey Sarah" (and "Sarah", if it proves reliable).
- Opens any app that appears in your app menu; since the MVP, also [everyday commands](#everyday-commands).
- Replies by voice and popup, and starts at login.

It does not type into apps, chat, or search the web.

## Workspaces and displays

| Say | What happens |
|---|---|
| "Hey Sarah, open terminal on second workspace" | opens it there and takes you to it |
| "Hey Sarah, open Chrome on secondary display" | the same, on the other screen |
| "Hey Sarah, move Chrome to third workspace" | moves the window you used last; you stay where you are |
| "Hey Sarah, move this window to primary display" | moves the window you are using |
| "Hey Sarah, move to first workspace" | the same: with no window named, the one you are using moves |

A workspace beyond the last one means the last one, and GNOME removes workspaces left empty. If GNOME is set to keep workspaces on the primary display only, SARAH says so when asked for a workspace on another display. SARAH does not change your display settings.

This and the next part need SARAH's GNOME extension, checked on GNOME Shell 46. `sarah install-service` switches it on; **log out and in once** afterwards. "Move and switch windows" in SARAH Settings turns the feature off.

## Closing, minimizing and maximizing

| Say | What happens |
|---|---|
| "Hey Sarah, close Chrome" | closes the Chrome window you used last, as if you clicked X |
| "Hey Sarah, close all Chrome windows" | closes every Chrome window |
| "Hey Sarah, minimize Chrome" | minimizes the window you used last |
| "Hey Sarah, maximize this window" | maximizes the window you are using |
| "Hey Sarah, restore Chrome" | brings back a minimized window, or returns a maximized one to its earlier size |

An app with unsaved work can still ask about it; SARAH never forces an app to end. An app that does not ask closes at once. "Close apps" and "Minimize and maximize" in SARAH Settings turn these off.

## Everyday commands

The **Commands** button in SARAH Settings lists all commands, old and new. Each starts with "Hey Sarah, ...". "the", "my" and "please" may be added; otherwise say it as written, or nothing happens. Numbers may be said as words, up to a hundred.

| Say | What happens |
|---|---|
| "make this window smaller" | a maximized, tiled or full-screen window returns to its earlier size; one wider or taller than 60% of the screen becomes no more than that |
| "make Chrome full screen" (or "big", "bigger") | maximizes it |
| "put Chrome on the left" (or "right") | gives it that half of its screen |
| "switch to Chrome" (or "go to Chrome") | brings it to the front, on whichever workspace; never opens it |
| "show desktop" (or "minimize all windows") | minimizes every window on this workspace |
| "go to second workspace", "go to next workspace", "go to previous workspace" | takes you there |
| "volume up", "volume down", "volume 50", "mute", "unmute" | the default output, in steps of 10, up to 100%; a volume set higher elsewhere is not brought down by "up" |
| "play", "pause", "next song", "previous video" | the music or video player; "resume" starts what she paused |
| "brightness up", "brightness down", "brightness 70" | where the screen can be dimmed |
| "dark mode on", "turn off dark mode" | GNOME's own dark style switch: apps that follow it change. Themes that are dark by themselves (GTK or shell theme) stay as they are; some desktops' own switch changes those too, SARAH's does not |
| "do not disturb on" | GNOME's own switch |
| "turn off Wi-Fi", "turn on Bluetooth" (also "switch", "enable" and "disable") | Wi-Fi through NetworkManager, Bluetooth through GNOME's own switch; no program is started and no password is asked for. Turning Bluetooth off cuts off a headset, mouse or keyboard. A switch on the computer itself that is off wins, and SARAH says so |
| "take a screenshot" | saves it in Pictures; the desktop asks permission the first time (see below) |
| "lock the screen" | locks it |
| "what time is it", "what's the date", "battery" | tells you |
| "how much space is left", "disk space", "storage" | the free space on the disk that holds your home folder, and that it is nearly full if under 10 percent is |
| "how much memory is used", "how much RAM is free", "memory usage" | the memory used and free; what caches hold counts as free |
| "computer status", "PC status", "how is my computer" | the disk, the memory and the battery, if there is one, in one reply |
| "set a timer for 10 minutes", "how much time is left", "cancel the timer" | a popup, a sound and a reply when it ends |
| "what is 15 percent of 2400", "12 times 8", "square root of 144" | the answer; also plus, minus, divided by and "5 squared" |
| "take a note buy milk and eggs" | adds a line with the date and time to `SARAH notes.md` in your Documents folder; also "make a note", "note down", "write down" |
| "take a note", then what you want noted | she says "Go ahead" and takes down what you say next, without her name, until 2 seconds of quiet or a minute; say "never mind" to drop it. A note or reminder said in one go may run up to a minute too |
| "open my notes" | opens that file |
| "remind me at 5 PM to call Rahim", "remind me in 20 minutes to stretch" | a sound, a reply and a popup that stays until you close it; also "tomorrow at 9" and days of the week |
| "what are my reminders", "cancel the last reminder", "cancel my reminders" | the next three; the one added last; all |
| "open YouTube" | a website from your list in SARAH Settings, in your browser; say "open YouTube website" if an app has that name |
| "open Downloads" | your folder; also Documents, Pictures, Music, Videos, Desktop and Home. Say "open Music folder" if an app has the same name |

**Screenshot permission.** The desktop knows SARAH only as "a program outside a sandbox", so one "Allow" is remembered for every such program, not for her alone. To take it back:

```bash
gdbus call --session --dest org.freedesktop.impl.portal.PermissionStore \
  --object-path /org/freedesktop/impl/portal/PermissionStore \
  --method org.freedesktop.impl.portal.PermissionStore.DeletePermission screenshot screenshot "''"
```

The window and workspace commands need the extension above; after upgrading, run `sarah install-service` again, then log out and in. "Move and switch windows", "Minimize and maximize", "Volume and media", "Screen and notifications", "Wi-Fi and Bluetooth", "Time, battery, timers, sums and computer status" and "Notes and reminders" in SARAH Settings turn these off (reminders already set still come); websites belong to "Open apps".

**Low battery.** At 20 percent, and again at 10, SARAH says so by herself, with a sound and a popup: "The battery is at 20 percent. Plug in the charger". She looks once a minute, between commands. Each level is said once, until the charger is in or the battery is back above 25 percent. "Low battery warning" in SARAH Settings turns this off; it does not depend on the switch for the "battery" question. GNOME's own notice still shows.

## Routines

A routine is a phrase of your own that does several things. Add one under **Routines** in SARAH Settings: the phrase, such as `start work`, and up to 10 commands, one on each line, written as you would say them:

```
open Chrome on first workspace
open Terminal on second workspace
volume 30
```

Say "Hey Sarah, start work". She says "Starting start work" once, carries out the commands in order without a reply for each, and at the end says only what went wrong, and the answers to any questions among them. She does not listen while a routine runs. In one routine she waits at most 30 seconds in all for windows to appear; after that she still opens the apps, but does not move the windows, and says so. After a step that opens a website or a folder, name the app in a later step ("maximize Chrome", not "maximize this window"), as she cannot tell which window that opened. Your phrase comes before everything else she knows. Websites are added in the same window.

## Tray icon

While SARAH listens she shows an icon in the top bar, with "SARAH Settings…" and "Turn SARAH off". No icon means she is not listening. "Hide the microphone icon" in Settings (off by default) removes the desktop's own microphone icon for SARAH only, and only while her tray icon is showing.

## Settings window

Open **SARAH Settings** from the app menu, say "Sarah, open SARAH Settings", or run `python -m sarah settings`. It switches listening, start-at-login and the desktop's microphone icon, picks the voice and sensitivity, turns off the popup shown after a command that worked, retrains your voice, turns tasks on or off and edits app nicknames and corrections. The **Commands** button at the top lists every command, with what to say. SARAH restarts for a few seconds after a change. Your choices are kept in `~/.config/sarah/config.toml`.

## When she mishears

If SARAH keeps hearing one phrase wrongly, add it under **Corrections** in SARAH Settings: "when SARAH hears *mix song*, understand *next song*". The popup that shows what she heard has a **Teach** button (point at the popup to see it), which opens this with the phrase filled in (the text of a popup cannot be copied). The whole phrase after "Sarah" has to match; capitals, punctuation and "please" do not matter. A correction is used only when what she heard is not a command, so it never changes one that works, and it can never close or quit anything or cancel reminders. If it is an app's name that she mishears ("couldn't find for fox"), give the app the nickname "for fox" instead.

If she hears a command wrongly, she may guess it. The guess is made by sound, with no model and no network, and only when nothing else fits: a command that is not one of hers, or an app, folder or website she cannot find. When she is sure, she carries it out and says so. When she is not, a popup asks "Did you mean: ...?" with **Yes** and **Teach** buttons; **Yes** does it, within a minute, and a newer command cancels it. She never guesses closing, quitting, locking, muting, cancelling, notes, reminders, timers, sums or numbers, and Wi-Fi and Bluetooth are only asked about. Turn it off with **Guess misheard commands** in SARAH Settings.

## Voices

Spoken replies use [Piper](https://github.com/OHF-Voice/piper1-gpl) (GPL-3.0-or-later) with five voices from `rhasspy/piper-voices`: Joe, John, Norman and Kristin are public domain or CC0. **Cori** is Cori Samuel's LibriVox recordings, from NVIDIA's Hi-Fi TTS dataset, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

There are also four **Bangla** voices (three male, one female). With one of them chosen, SARAH's replies and popups are in Bangla; commands are still spoken in English, and app names are said as they are written. They come from one Piper model trained on [Google's Bengali recordings](https://www.openslr.org/37/), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), and on [CMU INDIC](http://festvox.org/cmu_indic/index.html). After upgrading, run `python -m sarah setup` once to download them (77 MB).

## Target system

Linux with GNOME on Wayland (Ubuntu 24.04 family), Python 3.12, a microphone. No graphics card needed.

## Install from source

You need Linux with GNOME and Python 3.12 (an Ubuntu 24.04-based desktop), a microphone, about 1.2 GB of disk, and internet while installing.

```bash
sudo apt install git python3-venv python3-gi libportaudio2 espeak-ng speech-dispatcher libnotify-bin libglib2.0-bin libgtk-3-bin gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-gtk-3.0 gir1.2-ayatanaappindicator3-0.1
```

Run these where you want SARAH to live. She runs from that folder, so keep it where it is.

```bash
git clone https://github.com/mhebd/sarah.git
cd sarah
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip install --no-deps -r requirements-nodeps.txt
.venv/bin/python -m sarah setup
.venv/bin/python -m sarah train
.venv/bin/python -m sarah install-service
systemctl --user enable --now sarah
```

Then log out and in once, so that GNOME loads the window extension. The tray icon needs AppIndicator support. Ubuntu-based desktops usually have it; plain GNOME needs an extension.

After changing the code, run `systemctl --user restart sarah`. After changing `extension/`, run `install-service` again, then log out and in. A source folder's extension is used even if the package is installed too.

## Install from the package

Build it (no network needed, about a minute):

```bash
.venv/bin/python deb/build_deb.py
```

Install `dist/sarah_<version>_amd64.deb` with `sudo apt install ./dist/sarah_<version>_amd64.deb`. It puts SARAH and her Python libraries in `/opt/sarah`, the `sarah` command in `/usr/bin` and **SARAH Settings** in the app menu. Then each user runs, once:

```bash
sarah setup
sarah train
sarah install-service
systemctl --user enable --now sarah
```

To upgrade, install the newer `.deb`, then each user runs `sarah install-service`, `systemctl --user restart sarah`, and logs out and in.

To remove SARAH, first run `systemctl --user disable --now sarah` and `gnome-extensions disable sarah-windows@mhebd.github.io`, then `sudo apt remove sarah`. Your voice data and settings in `~/.config/sarah`, the models in `~/.local/share/sarah`, the service file, the menu entry and, for a source install, the extension in `~/.local/share/gnome-shell/extensions` stay until you delete them.

## Commands

Run from the project folder with `.venv/bin/python`, or use `sarah` in place of `python -m sarah` after installing the package.

| Command | What it does |
|---|---|
| `python -m sarah setup` | download the speech models and voices, once |
| `python -m sarah train` | teach SARAH your voice |
| `python -m sarah wake-test` | show when SARAH wakes, for tuning |
| `python -m sarah install-service` | write the login service file and the menu entry |
| `python -m sarah settings` | open the settings window |
| `systemctl --user enable --now sarah` | start now and at every login |
| `systemctl --user restart sarah` | load new training or settings |
| `systemctl --user disable --now sarah` | stop, and stay off at login |
| `journalctl --user -u sarah -f` | watch what the service does |
| `python -m sarah` | start listening |
| `python -m sarah run --explain` | the same, with a popup when speech is ignored |
| `python -m sarah open "claude desktop"` | open an app from typed text, for testing |
| `systemctl --user stop sarah` | stop until the next login |

Say "Sarah, open SARAH Settings" to open the settings window.

Only one copy listens at a time. Stop the service before using `sarah run --explain` or `wake-test`.

## Documents

| Document | Contents |
|---|---|
| [Licence](LICENSE) | GPL-3.0 |
| [Product requirements](docs/PRD.md) | what is being built and why |
| [Architecture](docs/ARCHITECTURE.md) | how it works |
| [Security](SECURITY.md) | the always-on microphone and how it is contained |
| [Testing](docs/TESTING.md) | how we know it works |
| [Roadmap](docs/ROADMAP.md) | MVP milestones and later ideas |
| [Decisions](docs/DECISIONS.md) | choices made and rejected |
| [MVP design](docs/specs/2026-12-27-sarah-mvp-design.md) | the approved design |
| [MVP build plan](docs/plans/2026-12-27-sarah-mvp-plan.md) | step-by-step tasks |
| [Workspaces design](docs/specs/2026-12-28-sarah-windows-design.md) | opening and moving windows |
| [Everyday commands design](docs/specs/2026-12-30-sarah-everyday-commands-design.md) | windows, sound, screen, timers and folders |
| [Settings design](docs/specs/2026-12-27-sarah-settings-design.md) | the settings window and voices |
| [Settings build plan](docs/plans/2026-12-27-sarah-settings-plan.md) | its tasks |
| [Contributing](CONTRIBUTING.md) | how to work on the project |
| [Agent rules](AGENTS.md) | instructions for AI coding agents |
| [Changelog](CHANGELOG.md) | what changed |

## Licence

SARAH is free software under the [GNU General Public License v3.0 or later](LICENSE), with no warranty. Copyright (C) 2026 the SARAH authors.

It builds on other people's work, each under its own licence:

| Part | Used for | Licence |
|---|---|---|
| [Piper](https://github.com/OHF-Voice/piper1-gpl) | spoken replies | GPL-3.0-or-later |
| [openWakeWord](https://github.com/dscripka/openWakeWord) | wake word | code Apache-2.0; pre-trained models CC BY-NC-SA 4.0 |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and Whisper | speech to text | MIT |
| [Silero VAD](https://github.com/snakers4/silero-vad) | telling speech from silence | MIT |
| Piper voices | the five voices | see [Voices](#voices) |

**Non-commercial limit:** `sarah setup` downloads openWakeWord's pre-trained model files, which its authors license for non-commercial use only. They are not stored in this repository. The `.deb` built here includes three of them, so do not sell or commercially distribute it.
