# Testing

## Automated (`pytest`)

No microphone, no real app launches, no network, and no change to the desktop: `tests/conftest.py` refuses them.

| Area | Checks |
|---|---|
| Parsing | command words, filler words, wake phrase removal, non-commands |
| App matching | exact, alias, near miss, no match; with a fake app list |
| Launching | the argument list passed to `gtk-launch` |
| Wake matching | matching and threshold logic with made-up feature data |
| Main loop | state changes with fake audio, wake, speech and app parts; every command with fake actions; timers with a made-up clock |
| Replies | every reply has its Bangla |

Speech recognition itself is checked with computer-generated speech, when the speech model is installed.

## Live (a person has to do these)

Record results in the table below. No audio is saved.

| Check | Target |
|---|---|
| Voice training | under 2 minutes, works right after |
| "Hey Sarah, open Claude desktop", 10 tries | at least 9 succeed |
| "Sarah, open Claude desktop", 10 tries | at least 9, or leave plain "Sarah" off |
| Time from end of speech to response | about 2 s |
| One hour of TV or music | at most 1 false wake, no app opens |
| Command with Claude closed | Claude opens |
| Command with Claude already open | no error |
| Log out and in | SARAH is listening |

### Running the voice tests

From the project folder, in a terminal. If SARAH runs at login, stop it first with `systemctl --user stop sarah`. Try the full command first: run `.venv/bin/python -m sarah run --explain`, then say "Hey Sarah, open Claude". Each wake prints what SARAH did. A popup shows anything it ignored.

To tune the voice match on its own:

1. `.venv/bin/python -m sarah train`
2. `.venv/bin/python -m sarah wake-test`, then say "Hey Sarah, open Claude" 10 times, each in one breath, pausing between tries. Count the wakes. Press Ctrl+C.
3. Run `wake-test` again and say "Sarah, open Claude" 10 times.
4. Leave `wake-test` running for an hour with TV or music on. Each line names the phrase that woke it. Press Ctrl+C for the total.

A "near miss" line means SARAH almost woke. If that happens often on real tries, move the Sensitivity slider in SARAH Settings towards "more"; if it wakes too often, towards "less". (The slider sets `threshold_offset` in `~/.config/sarah/config.toml`, which overrides `config.toml`.)

## Results

None published. Record your own checks here:

| Date | Check | Result |
|---|---|---|

## Settings window (by hand)

1. Open "SARAH Settings" from the app menu.
2. Change each control, close the window, open it again: the values are kept.
3. Press Test with each voice: each sounds right for its male or female label, and the four Bangla ones speak Bangla.
4. Change a setting six times in a row: SARAH is still listening.
5. Retrain your voice from the window.
6. Say "Sarah, open SARAH Settings".
7. Press "Commands": every command is listed; it scrolls with the wheel and the arrow keys, and Escape closes it.

## Tray and microphone icon (by hand)

1. SARAH on: her icon is in the top bar. Its menu opens Settings.
2. Switch on "Hide the microphone icon": the desktop's microphone icon goes, SARAH's stays, and she still hears you.
3. Open a voice recorder: the desktop's microphone icon appears for it.
4. "Turn SARAH off" in her menu: her icon goes and she no longer listens.

## Workspaces and displays (by hand)

After logging out and in, with a second screen plugged in:

1. "Open terminal on second workspace": you are taken to it.
2. "Move terminal to secondary display", then "move this window to primary display".
3. "Open Chrome on workspace three, secondary display".
4. Unplug the screen and ask for the secondary display: SARAH says there is none.
5. "Move to first workspace": the window in use moves.
6. Switch off "Move and switch windows" in SARAH Settings: she says it is off.

## Closing, minimizing and maximizing (by hand)

After logging out and in:

1. "Minimize terminal", then "restore terminal".
2. "Maximize this window", then "restore this window".
3. With two Terminal windows: "close terminal" closes one, "close all terminal windows" the rest.
4. Type in Text Editor without saving, then "close text editor": it asks about saving, and SARAH says it is still open.
5. Switch off "Close apps" in SARAH Settings: "close terminal" is refused, "minimize terminal" works.

## Everyday commands (by hand)

Automated tests use fakes, so none of these has been heard or seen on a real desktop by them. Run `sarah install-service` and log out and in first.

1. Window: "make this window smaller" after maximizing it; "put terminal on the left"; "switch to Files" from another workspace; "show desktop", then "restore it"; "go to second workspace", "go to previous workspace".
2. Volume: "volume up", "volume 30", "mute", "unmute": the sound and GNOME's slider follow. Muted, only the popup can answer.
3. Players: with music or a video playing in a player or a browser: "pause", "play", "next song", "previous song". With none open: she says nothing is playing.
4. Brightness (laptop or a screen GNOME can dim): "brightness down", "brightness 70".
5. "Dark mode on", then "dark mode off": apps that follow the system's style change; a theme that is dark by itself stays. "Do not disturb on", then send yourself a notification (`notify-send test`): no popup; "do not disturb off". With do not disturb on, see whether SARAH's own popups still show.
6. "Take a screenshot": the desktop asks once; allow it and the picture is in Pictures. The answer counts for every program outside a sandbox, not SARAH alone ([SECURITY.md](../SECURITY.md)). To take it back, or to be asked again and hear the refusal:

   ```bash
   gdbus call --session --dest org.freedesktop.impl.portal.PermissionStore \
     --object-path /org/freedesktop/impl/portal/PermissionStore \
     --method org.freedesktop.impl.portal.PermissionStore.DeletePermission screenshot screenshot "''"
   ```

7. "Lock the screen". Then, locked, say "volume up" (it works) and "switch to terminal" (she cannot control windows).
8. "Set a timer for 1 minute": popup, sound and reply when it ends; with "Speak replies" off, popup and sound.
9. "Set a timer for 2 minutes", suspend for 3 minutes, wake: it is announced.
10. "Set a timer for 1 minute", turn SARAH off and on after it has passed: it is announced when she starts.
11. "Open Downloads", "open Documents folder": the file manager shows them.
12. "What time is it", "what's the date", "battery", with an English and a Bangla voice.
13. "How much space is left", "how much memory is used", "computer status", with an English and a Bangla voice. The disk figures should be those of Files, and the memory close to `free -h`.
14. "Turn off Wi-Fi": the Wi-Fi menu shows it off and the reply is "Wi-Fi is off". "Turn on Wi-Fi": back on, and the reply is "Wi-Fi is on". Use a wired connection, or be ready to turn Wi-Fi on again by voice.
15. "Turn off Bluetooth" with a headset or mouse connected: it disconnects; the Bluetooth menu shows it off. "Turn on Bluetooth": back on, and the device can be reconnected. Also check that "Wi-Fi and Bluetooth" is listed in SARAH Settings and that its switch works.

## Low battery warning (by hand)

1. See and hear it without draining the battery, from the project folder:

   ```bash
   .venv/bin/python -c 'from sarah.battery import BatteryWarning; from sarah.feedback import Feedback; f = Feedback(True); f.chime(); f.say(BatteryWarning(lambda: (18, 2)).due())'
   ```

   This tries the sound, the popup and the built-in voice with a made-up reading of 18 percent. It does not try the reading of your battery, the look once a minute or your chosen voice; "battery" shows that the reading works.
2. For real, when the battery next runs down: at 20 percent the warning comes within a minute, once, and again at 10. Plug in: nothing more is said. Do it once with "Speak replies" off, and once with a Bangla voice.
3. Switch "Low battery warning" off in SARAH Settings, and restart SARAH with a low battery: nothing is said.

## Corrections (by hand)

1. Say something that is no command, such as "Sarah, mix song". On the "Heard: ..." popup (point at the popup to see its button; open the notification list if it has gone) press **Teach**: SARAH Settings opens with "mix song" filled in. Type "next song", press Add, and say it again with music playing: the next song starts. Put another window in front of SARAH Settings and press Teach on a later popup: Settings comes forward with the dialog.
2. Remove that correction. Under Corrections, press Add: hears "mix song", understand "next song". With music playing, say "Sarah, mix song": the next song starts.
3. Try "close terminal" as the command to understand: Add stays greyed out, and says why.
4. Remove it, and say it again: a popup says what was heard.

## Daily tasks (by hand)

Automated tests use fakes, and computer voices stood in for yours. Run `sarah install-service` and log out and in first.

1. Routine: under Routines in SARAH Settings add `start work` with a few commands, one a `open ... on second workspace`. Say "Hey Sarah, start work": one "Starting start work", the steps happen in order, and only what went wrong is said at the end. Add a step for an app you do not have: it is named as skipped. Say a command while the routine runs: it is not heard.
2. Website: "open YouTube", then "open Gmail website". The default browser shows the page. Add a website of your own in Settings and open it. With `journalctl --user -u sarah -f` open, no address appears.
3. Reminder: "remind me in 2 minutes to stretch": the reply names the time. When it is due there is a chime, the reply and a popup that stays until closed, also with do not disturb on. "What are my reminders", "cancel the last reminder". Set one, turn SARAH off, turn her on after its time: it is announced.
4. Note: "take a note buy milk and eggs", then "take a note", wait for "Go ahead" and speak with a short pause in the middle: one note with all of it. "take a note", then "never mind"; then "take a note" and stay silent. "Open my notes" shows `SARAH notes.md` in Documents. Is "Go ahead" ever in a note? Try with the speakers loud. Then say a note of 20 seconds in one breath, and a reminder of 10: nothing is cut off.
5. Sum: "what is 15 percent of 2400", "what is 12 times 8", "what is the square root of 144", with an English and a Bangla voice.

## Guessing a misheard command (by hand)

Automated tests use fakes; the guess itself is pure. Keep the switch "Guess misheard commands" on.

1. Say a command unclearly, or with a like-sounding word, such as "Sarah, dark mood off" or "Sarah, put Terminal on the lift". If SARAH carries it out and gives her usual reply, the sure guess works. If she only shows "Did you mean: ...?", press **Yes**: she then carries it out and gives her usual reply, voice included. The popup goes away by itself after a minute.
2. Ask a question, then say a newer command before pressing Yes: the question's popup goes away, and only the newer command is carried out.
3. Say "Sarah, close Terminal" wrongly, and "Sarah, turn off the TV" (which sounds like Wi-Fi): no window closes, and Wi-Fi is only asked about, never switched off.
4. Talk after her name, as with a friend ("Sarah, I think the meeting is at five"): nothing is carried out, and any popup has the "Heard: ..." text, not a question.
