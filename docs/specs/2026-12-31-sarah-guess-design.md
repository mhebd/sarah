# Guessing a misheard command: design

**Why.** The recogniser sometimes writes a command wrongly ("dark mood off", "put slack on the lift", "open remnant"), and SARAH then does nothing. The owner asked for a small model that would understand these. Three ways were measured on 2026-12-31, with computer voices, on 72 commands SARAH had not understood:

| Way | Put right | Wrong actions | Time | Memory |
|---|---|---|---|---|
| Compare by sound, no model, careful / bolder | 22 / 29 | 4 / 9 | 0.02 to 0.03 s | next to none |
| Needle, a 26-million-parameter tool-calling model | 8 | 3 | 0.07 s | about 150 MB |
| LFM2.5-350M | 0 | 0 | 0.4 s | about 785 MB |

The mistakes are in the sound of the words, which such models do not know. About 47 of the 72 could be put right by anyone at all from the text.

**Chosen.** Compare by sound, with no model. SARAH acts at once only when she is sure, and otherwise asks in a popup.

## When she guesses

Only after her name, and only when nothing else fits: no routine, no command, no correction; or a command on an app, folder or website that she cannot find.

She compares what she heard with every command she could be given: her fixed ones, and the ones on a window with the name of each app in the menu, each nickname, each website and each folder.

- **Sure** (very alike, and clearly more than any command that means something else): she does it at once. Her usual reply says what she did.
- **Not sure** (alike): she does nothing. The popup asks "Did you mean: maximize Terminal?" with a **Yes** button beside **Teach**. "Yes" carries it out. It is silent, as the "Heard" popup it replaces is.
- **Otherwise**: as before, "Heard: ..." or "I couldn't find ...".

## What she never guesses

- Closing or quitting, locking, muting, cancelling, notes, reminders, timers, sums, or a number such as a volume: not even as a question. A wrong one loses something or cannot be seen.
- Wi-Fi and Bluetooth: only as a question. "Turn off the TV" sounded like "turn off Wi-Fi" in the measurements.
- A task that is switched off, and steps of a routine.

## How it is built

- `sarah/sounds.py`: `guess(heard, apps, websites, folders) -> Guess | None`, where `Guess` holds the command as text and `sure`. Pure: no files, no desktop.
- `sarah/assistant.py`: asks for a guess at the two places above, puts its text through `parse` like anything said, and checks its kind again against the list of what may be guessed.
- `sarah/teach.py`: the waiting popup can have both buttons. "Yes" is handed to the main loop, which carries it out between commands, never in the waiting thread. A question is good for one minute, and only the newest one counts.
- A switch in Settings, "Guess misheard commands", on by default.

As everywhere: nothing heard is written or logged, and there is no network.

## Checks

- Tuned on the clips of the measurement; then measured once on new sentences in other voices. Aim: no wrong action among the sure ones, from commands or from ordinary talk.
- Only the owner can check it with their own voice.
