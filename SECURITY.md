# Security and privacy

SARAH keeps the microphone open. These rules limit what that can do. They apply to the login service too.

## Rules

| Area | Rule |
|---|---|
| Audio | Held in memory only. Never written to disk, never sent off the PC. |
| Notes | After "take a note" alone, the next thing said is taken down without her name, for at most a minute. The file is only added to, never rewritten, and is left alone if it is a link out of your home folder. If a note cannot be saved, its words stay in a popup, so they are not lost. |
| Network | None while running. Speech models and voices are downloaded once, during setup. |
| Voices | Twelve files from a fixed revision of `rhasspy/piper-voices`, each kept only if its checksum matches. |
| Actions | Only apps in the desktop app list can be launched (SARAH Settings is one of them). Windows can be moved, resized, switched to, minimized, maximized and closed. Closing is a request, as clicking X: the app can ask about unsaved work, and is never forced to end. SARAH also opens your own folders (Home, Desktop, Documents, Downloads, Music, Pictures, Videos), changes the volume, media players, brightness, dark mode and do not disturb, takes a screenshot, locks the screen, tells the time, date and battery and how full the disk and memory are (read from the kernel), warns of a low battery, runs timers, works out sums, keeps reminders, and adds lines to one notes file in your Documents folder. Websites are opened only from your own list; nothing heard is put into an address. Wi-Fi and Bluetooth can be switched on and off through NetworkManager and GNOME's own settings, with no program started and no password asked for. SARAH makes no network call herself; switching Wi-Fi off does cut the network for everyone on the PC, and anyone who can talk to her can do this. Nothing shuts down, restarts, deletes files or sends. |
| Programs | No shell, and no command line is put together from speech: every program is started with its arguments as a list. `wpctl` is given fixed words and a checked number; `gtk-launch` the ID of an app taken from the app list; `notify-send` and `spd-say` the text of a popup or reply, after `--`, which can name an app or repeat what was heard; `gio open` one folder, one web address from your list or your notes file, and what the app it starts prints is thrown away, as it can hold addresses; `setpriv` fixed words before the `notify-send` of a popup with a button; SARAH Settings, started from that button, what was heard as one argument, `--teach=TEXT`; `canberra-gtk-play` and `systemctl` only fixed words. |
| Window extension | A GNOME Shell extension of SARAH's offers five session D-Bus methods: list windows (app IDs, positions, sizes and states, never titles); move one to a workspace or display; close, minimize, maximize, restore, shrink or switch to one; give one a position and size; and change workspace. Any program in your session can call them. |
| Players | Of a music or video player only whether it is playing and whether it can skip are read, never what is playing. |
| Screenshots | Only when asked for, through the desktop's screenshot portal, which saves the picture in Pictures. SARAH never reads it, and her extension cannot take one. The portal's permission is not SARAH's alone: see [Screenshot permission](#screenshot-permission). |
| Timers | End times and lengths, in `$XDG_RUNTIME_DIR/sarah-timers.json`, readable by you only (mode 0600). Gone when you log out. |
| Voiceprint | Numbers derived from your voice, in `~/.config/sarah/voiceprint.npz`, readable by you only (mode 0600). Delete the file to remove it. |
| Heard text | Shown in popups. Not written to logs. Stored only when you ask for it: a correction keeps the misheard phrase in `~/.config/sarah/config.toml`, a reminder keeps its words in `~/.local/share/sarah/reminders.json` (mode 0600) until it has been announced or you cancel it (a reminders file that is damaged is set aside as `reminders.json.damaged`, and keeps its words until you delete it), and a note stays in `SARAH notes.md` in your Documents folder (mode 0600 when SARAH creates it) until you remove it. None of it is logged. |
| Reminder popups | The words of a reminder stay on the screen and in the notification list until you close them. Whether they show on a locked screen is your GNOME notification setting. |
| Routines | A routine is the commands you wrote, run when you say its phrase. Unlike a correction it may close apps or lock the screen, because you wrote that down. Each command obeys its own switch and is checked again when run, as the file can be edited by hand. |
| Teach button | What was heard is an argument of the waiting `notify-send` (at most 10 minutes) and, if you press Teach, of the settings window while it is open. Programs on this PC can read the arguments of running programs. Nothing is saved unless you press Add. |
| Guessed commands | A misheard sentence can now cause an action. It is matched by sound with no model and no network, against the names SARAH knows: apps, nicknames, websites and folders that exist. Carried out at once only when the match is sure; otherwise asked about in a popup, and done only if you press Yes within a minute, and then the same checks are made again. Never guessed: closing, quitting, locking, muting, cancelling, notes, reminders, timers, sums and numbers. Wi-Fi and Bluetooth are only asked about. Nothing heard is written or logged. |
| Corrections | Used only when what was heard is no command, so one never changes a command that works. One can never close or quit anything, or cancel reminders, directly or through a routine; this is checked when saved and again when used, as the file can be edited by hand. |
| Privileges | Runs as your user, as a systemd user service. Never as root. |
| Dependencies | Versions pinned in the requirements file. |
| Listening sign | SARAH's tray icon shows while she listens. The desktop's microphone icon shows too, unless you switch on "Hide the microphone icon". |
| Off switch | `systemctl --user stop sarah` until next login; `disable --now` to keep it off |

"Hide the microphone icon" works by labelling SARAH's microphone use `org.gnome.VolumeControl`, which GNOME does not mark. With it on, her tray icon is the only sign that the microphone is open, for you and anyone else at the PC. Other apps, including those SARAH opens, are still marked. If the tray icon cannot show, the desktop's icon comes back.

Popups with heard text may stay in the desktop's notification list until you clear them.

## Screenshot permission

The first time, the desktop asks whether a screenshot may be taken, and remembers the answer. SARAH runs as an ordinary user service, so the desktop cannot tell her from other programs: it knows her only as "a program outside a sandbox". **One "Allow" is remembered for every such program, not for SARAH alone**, and any of them can then take screenshots through the portal without asking. A "Deny" is remembered for them all as well.

To take the permission back (the desktop then asks again the next time):

```bash
gdbus call --session --dest org.freedesktop.impl.portal.PermissionStore \
  --object-path /org/freedesktop/impl/portal/PermissionStore \
  --method org.freedesktop.impl.portal.PermissionStore.DeletePermission screenshot screenshot "''"
```

## Threats

| Threat | Effect | Response |
|---|---|---|
| TV or conversation wakes SARAH | An unwanted app might open, or a window close | The transcribed words must include "Sarah" and a command; threshold set from your background speech; tested for an hour |
| Someone imitates your voice, or plays a recording of it | They can open an app, close a window or run a routine of yours; an app that does not ask loses unsaved work | Accepted: this is not authentication. "Close apps" can be switched off |
| Misheard command | Wrong app opens, wrong window closes, or one of the everyday commands runs | Weak matches launch nothing. Closing and switching take only an app's name, part of it or its nickname; closing takes one window unless "all" is said, and never "all but". Every other command has to fit one of its forms exactly. A half-heard command word is repaired for maximize, minimize and restore, never for close |
| A stranger's voice, a TV or a mishearing runs an everyday command | The sound gets loud (up to 100%) or muted, music stops or skips, the screen dims (never below 5%) or changes colours, notification popups stop showing, windows are minimized or rearranged, a folder or website opens, the screen locks, Wi-Fi or Bluetooth is switched off or on, a screenshot is saved on this PC (once you have allowed it, without asking again), lines are added to your notes or your reminders, or every timer or reminder is cancelled | All of it can be undone by hand except a cancelled timer or reminder (an added note or reminder is removed from its file or cancelled); only a browser opening one of your own websites reaches the network. "Volume and media", "Screen and notifications", "Wi-Fi and Bluetooth", "Time, battery, timers, sums and computer status", "Notes and reminders", "Move and switch windows" and "Minimize and maximize" can be switched off. Wi-Fi and Bluetooth can be switched back on by voice |
| You allow the screenshot question for SARAH | Every program of yours outside a sandbox can then take screenshots through the portal without asking | Do not allow it, or take it back with the command under [Screenshot permission](#screenshot-permission); "Screen and notifications" stops SARAH asking |
| Someone speaks to a locked PC | SARAH does not check whether the screen is locked, so she keeps listening. Window commands fail, as GNOME switches her extension off; the others still run: apps and folders open behind the lock screen, sound, players, brightness, dark mode and do not disturb change, Wi-Fi and Bluetooth switch, timers and reminders can be set or cancelled, your reminders are read out, notes can be taken and opened, and the time, date, battery, disk and memory are told. A screenshot asked for then has not been tried | Switch off what you do not want, or turn SARAH off when you leave the PC |
| You talk to someone called Sarah | "Sarah, close the window" closes the one in use | Accepted: the app can still ask; "Close apps" can be switched off |
| A malicious desktop entry in your home folder | Launched if you ask for it by name | Same trust as your app menu |
| Voiceprint file copied | Someone gets voice-derived numbers | User-only permissions; no audio inside |

**Voice matching is not a lock.** Never use it to protect anything, and do not add actions that delete, send or buy without a new review of this document (closing windows was reviewed on 2026-12-29, the everyday commands on 2026-12-30).

## Reporting a problem

This is a personal project. Report problems by opening an issue at https://github.com/mhebd/sarah/issues.
