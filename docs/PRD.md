# Product requirements: SARAH MVP

## Problem

Opening apps means reaching for the keyboard or mouse. SARAH lets you ask for them by voice, as the first step towards a wider assistant.

## User

One person at their own PC, speaking English to a Linux desktop. Replies can be in English or Bangla.

## User stories

1. I say "Hey Sarah, open Claude desktop" and Claude opens.
2. I teach SARAH my voice in a couple of minutes, and it works straight away.
3. I hear and see what SARAH is doing, so I know it understood.
4. When it cannot find an app, it says so and does nothing.
5. SARAH is listening after I log in, without my starting it.
6. I can turn it off.

## Requirements

| ID | Requirement |
|---|---|
| R1 | Wake on "Hey Sarah" or "Sarah" after live voice training, and act only if the transcribed words include "Sarah". |
| R2 | Understand "open", "launch" and "start" followed by an app name. |
| R3 | Open any app shown in the desktop app menu. |
| R4 | Reply by voice and popup. |
| R5 | Work offline. |
| R6 | Never save recordings or send audio off the PC. |
| R7 | Run in the background and start at login. |
| R8 | Allow aliases for app names, and a setting to turn the voice reply off. |

## Success measures

These targets were proposed in the approved design.

- Training takes under 2 minutes.
- "Hey Sarah, open Claude desktop" works at least 9 times in 10.
- A response in about 2 seconds.
- At most 1 false wake in an hour of TV or music, with no app opened.
- With the app already open, repeating the command causes no error.

## Out of scope

Typing into apps; web search; web addresses made from what is said; chat or a language model; a window interface other than SARAH Settings; commands in other languages; apps with no menu entry; shutting down, restarting or sleeping.

Added after the MVP: moving, closing and resizing windows (designs for [moving](specs/2026-12-28-sarah-windows-design.md) and [closing](specs/2026-12-29-sarah-window-actions-design.md)) and [everyday commands](specs/2026-12-30-sarah-everyday-commands-design.md) for windows, sound, the screen, timers and folders, and [daily tasks](specs/2026-12-30-sarah-daily-design.md): your own routines and websites, reminders, notes and sums; and [the computer's status](specs/2026-12-30-sarah-status-design.md): the disk, the memory and a low battery warning; and [Wi-Fi and Bluetooth switches](specs/2026-12-30-sarah-radios-design.md). Then [guessing a misheard command](specs/2026-12-31-sarah-guess-design.md) by sound, carried out when sure and otherwise asked about.

## Risks

| Risk | Plan |
|---|---|
| Voice training from a few samples is not accurate enough | Measure it early. Fall back to finding "Sarah" in transcribed speech, and tell the user. |
| "Sarah" alone triggers by accident | The transcribed words must include "Sarah" and a command |
| App names are misheard ("Claude" as "cloud") | Give the recogniser an example command as a hint; aliases |
| Recognition is slow on the CPU | Use a smaller speech model |
