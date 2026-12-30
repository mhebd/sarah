# Changelog

## Unreleased

### Added
- Project documents: requirements, architecture, security, testing, roadmap, decisions, approved MVP design and build plan.
- Open an app from typed text: `python -m sarah open "claude desktop"`.
- Model download: `python -m sarah setup`.
- Command parsing, microphone capture, speech detection and voice-sample wake matching (not yet usable by voice).
- Voice training (`python -m sarah train`) and a wake tester (`python -m sarah wake-test`).
- Spoken commands: `python -m sarah` listens, checks that the words include "Sarah", opens the app and replies by voice and popup.
- Starts at login as a user service; problems are shown in popups; only one copy listens.
- Your own settings file, `~/.config/sarah/config.toml`, overrides the defaults.
- A task can be switched off; "Sarah, open SARAH Settings" opens the settings window.
- `install-service` also adds "SARAH Settings" to the app menu.
- Voice training is saved only after it finishes; a stopped retrain keeps the old one.
- Replies use one of seven natural voices (default: John).
- A "SARAH Settings" window: listening, start at login, voice, sensitivity, retraining, tasks and nicknames.
- A tray icon while SARAH listens, and a setting to hide the desktop's microphone icon.
- The popup shown when an app opens can be switched off.
- A `.deb` package, built with `deb/build_deb.py`.
- Licensed under GPL-3.0-or-later; install steps in the README.
- 0.2.0: open apps on a chosen workspace or display, and move open windows (needs SARAH's GNOME extension).
- Unreleased: close, minimize, maximize and restore windows by voice, each with a switch in Settings (run `install-service` again, then log out and in, for the new extension).
- SARAH Settings has the tray icon as its app icon.
- Four Bangla voices; with one of them SARAH replies in Bangla (run `setup` once to download them).
- Commands spoken with a Bangla accent are understood better, and "move to first workspace" moves the window in use.
- Everyday commands: make a window smaller or full screen, put it on the left or right, switch to an app, show the desktop, change workspace, volume and mute, music and video players, brightness, dark mode, do not disturb, screenshot, lock, time, date, battery, timers, and your own folders (run `install-service` again, then log out and in, for the new extension).
- A "Commands" button in SARAH Settings shows an example of every command.
- "Resume" starts the players SARAH paused, and she says when a player cannot skip.
- "Volume up" leaves a volume already over 100% as it is, and the reply names the workspace really gone to.
- A nickname or app named exactly as said, "my" included, opens in place of the folder.
- A maximized or tiled window that cannot take half the screen is left maximized or tiled.
- A few often misheard commands are put right ("brighten this down", "hot time is it", "open down modes folder" and the like).
- SARAH Settings has switches for "Volume and media", "Screen and notifications" and "Time, battery and timers", and "Move windows" is now "Move and switch windows".
- Commands spoken with a Bangla accent are heard a little better (the recogniser searches harder).
- Corrections: when SARAH mishears a phrase, she can be told which command was meant (a `[corrections]` table in your settings).
- A "Corrections" list in SARAH Settings; `python -m sarah settings --teach=TEXT` opens it with the phrase filled in.
- A "Teach" button on the popup that shows what was heard, opening SARAH Settings with the phrase filled in.
- Folders, websites and notes open with `gio`; what the opened app prints no longer goes into SARAH's log, as it can hold addresses.
- Websites: "open YouTube" opens a site from your own list in your browser.
- Sums: "what is 15 percent of 2400" is worked out and said; the switch "Time, battery and timers" is now "Time, battery, timers and sums".
- Reminders: "remind me at 5 to call Rahim", listed and cancelled by voice; when due, a sound, a spoken reply and a popup that stays until closed. A new switch, "Notes and reminders".
- Notes: "take a note buy milk and eggs", or "take a note" and then say it; "open my notes" opens them. A note or reminder may take up to a minute to say.
- Routines: a phrase of your own, such as "start work", runs up to 10 commands you chose in SARAH Settings, and waits at most 30 seconds in all for windows.
- A list of websites and of routines in SARAH Settings.
- A reminder whose "to" was written as "2" after the time ("at 5-2 call") no longer keeps the 2 in its text.
- Computer status: "how much space is left", "how much memory is used" and "computer status" (disk, memory and battery in one reply); the switch "Time, battery, timers and sums" is now "Time, battery, timers, sums and computer status".
- Wi-Fi and Bluetooth: "turn off Wi-Fi" and "turn on Bluetooth" (also "switch", "enable" and "disable"), with their own switch in Settings, "Wi-Fi and Bluetooth".
- Low battery warning: at 20 and at 10 percent SARAH says so by herself, with a sound and a popup; "Low battery warning" in SARAH Settings turns it off.
