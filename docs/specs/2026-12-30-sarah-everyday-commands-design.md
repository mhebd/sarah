# Everyday commands: design

Approved by the owner on 2026-12-30: all the low-risk commands offered, and a button in SARAH Settings that shows an example of every command.

## Not included
Shutdown, restart, sleep, Wi-Fi and Bluetooth switches, web sites, routines, commands in Bangla, dictation, chat.

## Commands
"X" is an app name, or "this", "it", "this window" for the window in use. "the", "my" and "please" may be added anywhere they are natural. A command that does not fit exactly is not a command: nothing happens except the usual "Heard" popup.

| Said | `Parsed.kind` | Fields | Switch |
|---|---|---|---|
| make X small / smaller | `shrink` | name | window_size |
| make X big / bigger / full screen | `maximize` (as today) | name | window_size |
| show desktop; minimize all windows | `desktop` | | window_size |
| switch to X; go to X | `switch` | name | move_windows |
| put / move X on (to) the left / right (side, half) | `tile` | name, option `left`/`right` | move_windows |
| go / switch to second workspace, workspace 2 | `workspace` | workspace | move_windows |
| go / switch to next / previous workspace | `workspace` | option `next`/`previous` | move_windows |
| volume up / down; turn up / down the volume; turn the volume up; increase / decrease the volume | `volume` | option `up`/`down` | sound |
| volume 50; volume 50 percent; set (turn) the volume to 50 | `volume` | amount | sound |
| mute; unmute (the volume, the sound) | `volume` | option `mute`/`unmute` | sound |
| play; pause; resume; stop / play / pause / resume the music (song, video) | `media` | option `play`/`pause` | sound |
| next / previous song (track, video) | `media` | option `next`/`previous` | sound |
| brightness: the same forms as volume | `brightness` | option or amount | desktop |
| dark mode on / off; turn on / off dark mode; light mode on | `dark_mode` | option `on`/`off` | desktop |
| do not disturb on / off; turn on / off do not disturb | `quiet` | option `on`/`off` | desktop |
| take a screenshot | `screenshot` | | desktop |
| lock the screen (computer) | `lock` | | desktop |
| what time is it; what's the time; tell me the time | `time` | | answers |
| what's the date; what day is it | `date` | | answers |
| battery; how much battery is left; battery level | `battery` | | answers |
| set a timer for 10 minutes; 10 minute timer; 1 hour 30 minutes; half an hour; 90 seconds | `timer` | amount in seconds | answers |
| cancel / stop the timer | `cancel_timer` | | answers |
| how much time is left (on the timer) | `timer_left` | | answers |
| open Downloads (folder); Documents, Pictures, Music, Videos, Desktop, Home | `open` (as today), folder decided when no app has exactly that name; with the word "folder" always the folder | name | open_apps |

`Parsed` gains `option: str = ""` and `amount: int | None = None`.

New switches: `sound` "Volume and media", `desktop` "Screen and notifications", `answers` "Time, battery and timers". `move_windows` keeps its key; its label becomes "Move and switch windows".

## Behaviour
- **shrink**: a maximized, tiled or full-screen window returns to its earlier size. One that is none of those but wider or taller than 60% of the work area becomes at most 60% of each, centred. Otherwise "X is already small". A minimized window is not brought back: "X is minimized".
- **tile**: exactly the left or right half of the work area of the window's display; brings back a minimized window first. A window that cannot be resized: "I couldn't move X".
- **switch**: brings the app's last used window to the front, going to its workspace, and brings it back if minimized. Not open: "X isn't open". It never opens an app.
- **desktop**: minimizes every window on the workspace you are looking at that allows it. None: "There is no window to minimize".
- **workspace**: past the last one means the last one, as when moving. "previous" on the first and "next" on the last: "There is no other workspace there".
- **volume**: steps of 10 on the default output. A number is limited to 0 to 100 and unmutes. "up" also unmutes and stops at 100; over 100 (GNOME allows 150) it leaves the volume alone, and "down" goes 10 below it.
- **media**: over MPRIS on the session bus. "pause" pauses every player that is playing. "play", "next" and "previous" go to the one playing, else to those SARAH paused last if they are still paused ("play" resumes them all), else to the first paused one. A player that says it cannot skip: "This player can't skip". No player: "Nothing is playing". Never read or say a title.
- **brightness**: `org.gnome.SettingsDaemon.Power.Screen`, steps of 10, never below 5. No backlight: "I can't change the brightness of this screen".
- **dark mode**: only `org.gnome.desktop.interface color-scheme` (`prefer-dark`, `default`), as GNOME's own switch does. No theme is changed, so a theme that is dark by itself stays dark.
- **do not disturb**: `org.gnome.desktop.notifications show-banners`, as GNOME's own switch does.
- **screenshot**: through the desktop portal (`org.freedesktop.portal.Screenshot`, not interactive), which asks the user's permission itself and saves the file in Pictures. **Not** through SARAH's extension: any program on the session bus could then photograph the screen unasked.
- **lock**: `org.gnome.ScreenSaver` `Lock`.
- **timers**: kept as end times in a file in `$XDG_RUNTIME_DIR` (mode 600), because every settings change restarts SARAH. No threads: checked from `Assistant.feed` while idle, about once a second. When one ends: "Your 10 minute timer is done", said and always shown as a popup, and a sound (`canberra-gtk-play`, if there) as the voice may be off. One that ended while SARAH was off is announced when she starts. 1 second to 24 hours; several at once; "cancel the timer" cancels all. "How much time is left" answers for the one ending first.
- **time and date**: "It's 3:45 PM", "It's Wednesday, 30 December". In Bangla the time and date are said the Bangla way, with Bangla digits, month and day names and the part of the day.
- A command that worked uses `Feedback.opened` (its popup can be switched off); a problem, and every answer to a question, uses `Feedback.say`.

## Rules that stay
No shell, no network, no command built from speech: every program run has a fixed argument list, and only a checked number or one of a fixed set of words goes in it. Nothing heard is logged. Every reply has its Bangla. SARAH's extension must keep working with an old copy still loaded: `NO_EXTENSION` is the reply until the next login.

## Parts
| Module | Job |
|---|---|
| `extension/extension.js`, `sarah/windows.py` | shrink, tile, switch, desktop, workspace |
| `sarah/sound.py` | volume and mute (`wpctl`) |
| `sarah/media.py` | players, over MPRIS |
| `sarah/desktop.py` | brightness, dark mode, do not disturb, screenshot, lock |
| `sarah/timers.py` | timers |
| `sarah/facts.py` | time, date, battery (UPower) |
| `sarah/folders.py` | the user's own folders, from `GLib.get_user_special_dir`, opened with the default file manager |
| `sarah/examples.py` | the example list: groups of (what to say, what it does) |
| `sarah/intent.py`, `assistant.py`, `tasks.py`, `replies.py`, `settings_window.py` | joining them up |

`Placer` methods return a problem or None, as today. The new system modules return `Outcome(ok: bool, reply: str)` (in `sarah/outcome.py`), with English replies.

## Examples button
A labelled button "Commands" in the header bar of SARAH Settings, always in view, opens a dialog with every kind of command in groups: what to say, and what it does. The list comes from `sarah/examples.py`. A test parses every example and checks that it is a command, and that every `Parsed.kind` has at least one.
