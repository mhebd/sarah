# Security and privacy

SARAH keeps the microphone open. These rules limit what that can do. They apply to the login service too.

## Rules

| Area | Rule |
|---|---|
| Audio | Held in memory only. Never written to disk, never sent off the PC. |
| Network | None while running. Speech models and voices are downloaded once, during setup. |
| Voices | Seven files from a fixed revision of `rhasspy/piper-voices`, each kept only if its checksum matches. |
| Actions | Only apps in the desktop app list can be launched (SARAH Settings is one of them), and windows can be moved, minimized, maximized and closed. Closing is a request, as clicking X: the app can ask about unsaved work, and is never forced to end. No shell commands, no arguments taken from speech. |
| Window extension | A GNOME Shell extension of SARAH's offers three session D-Bus methods: list windows (app IDs, positions and states, never titles), move one, and close, minimize, maximize or restore one. Any program in your session can call them. |
| Voiceprint | Numbers derived from your voice, in `~/.config/sarah/voiceprint.npz`, readable by you only (mode 0600). Delete the file to remove it. |
| Heard text | Shown in popups. Not written to logs. |
| Privileges | Runs as your user, as a systemd user service. Never as root. |
| Dependencies | Versions pinned in the requirements file. |
| Listening sign | SARAH's tray icon shows while she listens. The desktop's microphone icon shows too, unless you switch on "Hide the microphone icon". |
| Off switch | `systemctl --user stop sarah` until next login; `disable --now` to keep it off |

"Hide the microphone icon" works by labelling SARAH's microphone use `org.gnome.VolumeControl`, which GNOME does not mark. With it on, her tray icon is the only sign that the microphone is open, for you and anyone else at the PC. Other apps, including those SARAH opens, are still marked. If the tray icon cannot show, the desktop's icon comes back.

Popups with heard text may stay in the desktop's notification list until you clear them.

## Threats

| Threat | Effect | Response |
|---|---|---|
| TV or conversation wakes SARAH | An unwanted app might open, or a window close | The transcribed words must include "Sarah" and a command; threshold set from your background speech; tested for an hour |
| Someone imitates your voice, or plays a recording of it | They can open an app, or close a window; an app that does not ask loses unsaved work | Accepted: this is not authentication. "Close apps" can be switched off |
| Misheard command | Wrong app opens, or wrong window closes | Weak matches launch nothing. Closing takes only an app's name, part of it or its nickname, one window unless "all" is said, and never "all but". A half-heard command word is repaired for maximize, minimize and restore, never for close |
| You talk to someone called Sarah | "Sarah, close the window" closes the one in use | Accepted: the app can still ask; "Close apps" can be switched off |
| A malicious desktop entry in your home folder | Launched if you ask for it by name | Same trust as your app menu |
| Voiceprint file copied | Someone gets voice-derived numbers | User-only permissions; no audio inside |

**Voice matching is not a lock.** Never use it to protect anything, and do not add actions that delete, send or buy without a new review of this document (closing windows was reviewed on 2026-12-29).

## Reporting a problem

This is a personal project. Report problems by opening an issue at https://github.com/mhebd/sarah/issues.
