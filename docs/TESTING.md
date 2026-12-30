# Testing

## Automated (`pytest`)

No microphone, no real app launches, no network.

| Area | Checks |
|---|---|
| Parsing | command words, filler words, wake phrase removal, non-commands |
| App matching | exact, alias, near miss, no match; with a fake app list |
| Launching | the argument list passed to `gtk-launch` |
| Wake matching | matching and threshold logic with made-up feature data |
| Main loop | state changes with fake audio, wake, speech and app parts |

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
6. Switch off "Move windows" in SARAH Settings: she says it is off.

## Closing, minimizing and maximizing (by hand)

After logging out and in:

1. "Minimize terminal", then "restore terminal".
2. "Maximize this window", then "restore this window".
3. With two Terminal windows: "close terminal" closes one, "close all terminal windows" the rest.
4. Type in Text Editor without saving, then "close text editor": it asks about saving, and SARAH says it is still open.
5. Switch off "Close apps" in SARAH Settings: "close terminal" is refused, "minimize terminal" works.
