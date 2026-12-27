# SARAH Settings window and natural voices: design

Builds on the [MVP design](2026-12-27-sarah-mvp-design.md), which is built and running as a login service (`sarah.service`).

## Intent
The owner wants to control SARAH without editing files or typing commands (my reading). SARAH keeps running in the background; a separate window is opened only to change settings. The owner also wants a choice of voices: 4 male, 3 female. More tasks (closing apps, others) come later, and each must be switchable on or off here.

## Goals
- A "SARAH Settings" window, opened from the app menu or by saying "Sarah, open SARAH Settings".
- Listening on/off, start at login, spoken replies on/off, voice choice with a test button, plain "Sarah" on/off, sensitivity, retraining the voice, task switches, app nicknames.
- Seven natural, offline voices.
- A change takes effect without the owner doing anything else.

## Non-goals
Closing apps or any new task; a top-bar icon; more than one trained user; languages other than English; adding or cloning voices; a light/dark or look setting.

## Anti-goals
- A settings window that must be open for SARAH to work.
- Any network use by the window or the service.
- Saving voice audio, during retraining or testing.
- Losing a working voice training because a retrain was cancelled or failed.

## Constraints
- GNOME on Wayland, with GTK 4 and libadwaita 1.5 or newer, and `gi` available to the virtualenv.
- The login service runs from the project's working tree, so half-built code is picked up if the service restarts. Stop the service while building.
- Only one SARAH may hold the microphone.

## Approaches
| For | Chosen | Rejected, and why |
|---|---|---|
| Window | GTK 4 + libadwaita, looks like system Settings, nothing to install (my call) | A web page in the browser: needs a local server that could change microphone settings. Qt: a large download and looks foreign |
| Voices | **Piper neural voices** (owner's choice) | The built-in `espeak-ng`: no download but robotic. Cloud voices: audio and text leave the PC |
| Applying changes | Save the file, restart the service (my call) | A live control channel between window and service: more code for a few seconds saved |

## Design

### Window
`python -m sarah settings`, also installed as a menu entry "SARAH Settings".

| Group | Control | Effect |
|---|---|---|
| General | SARAH is listening | `systemctl --user start` / `stop sarah` |
| General | Start when I log in | `enable` / `disable`; writes the service file first if missing |
| Voice | Speak replies | `voice` |
| Voice | Voice (list of 7) and Test | `voice_name`; Test speaks "Hello, this is how I will sound." from the window itself |
| Wake word | Wake on "Sarah" without "Hey" | `allow_plain_sarah` |
| Wake word | Sensitivity slider, less to more | `threshold_offset` from +0.03 to -0.05; default -0.02 |
| Wake word | Retrain my voice | see below |
| Tasks | Open apps | `[tasks] open_apps` |
| App nicknames | list; add (what you say, which app), remove | `[aliases]` |

The window shows whether the service is running, and says why if it cannot start (for example, no voice training).

### Settings file
The window writes `~/.config/sarah/config.toml`. The project's `config.toml` stays as the defaults; the user file overrides it, key by key (aliases and tasks: the user file's table replaces the default one). A change is saved at once, and a running service is restarted about a second after the last change. While it restarts (a few seconds) the window says "Applying…".

### Tasks
A task is a name, a label for the window, and the code that runs it. v1 has one: "Open apps". Turned off, SARAH answers "Opening apps is turned off". A later task appears in the window by being added to this list.

Opening SARAH Settings by voice always works, even with "Open apps" off, so there is always a spoken way back to the switch (my call). It is a built-in command, checked before the task switches, and does not depend on the app list or nicknames.

### Voices
| Shown as | Piper voice | Licence on its model card |
|---|---|---|
| Joe (male, US) | `en_US-joe-medium` | CC0 |
| John (male, US) | `en_US-john-medium` | public domain |
| Norman (male, US) | `en_US-norman-medium` | public domain |
| Bryce (male, US) | `en_US-bryce-medium` | public domain |
| Kristin (female, US) | `en_US-kristin-medium` | public domain |
| Linda (female, US) | `en_US-ljspeech-medium` | public domain |
| Cori (female, UK) | `en_GB-cori-medium` | CC BY 4.0 (credit: Cori Samuel, LibriVox; Hi-Fi TTS dataset) |

Default: John. About 63 MB each, 445 MB together, from Hugging Face `rhasspy/piper-voices`; engine `piper-tts` 1.9.2 from PyPI (about 35 MB). All seven are downloaded once by `python -m sarah setup`, so the window never uses the network. Speech is made and played from memory. If the chosen voice cannot be loaded, SARAH falls back to `spd-say`.

The `piper-tts` engine is GPL-3.0-or-later. That is fine for personal use; if the project is ever shared, it affects which licence SARAH can have.

### Retraining
The window stops the service, runs the existing training with its prompts, counters and results shown in the window, then starts the service again. The new training is held until the whole run, including the final check, has ended (my call):

- **Good result** (background clear and every check recognised): saved automatically.
- **Poor result** (background too close, or any check missed): the window shows what went wrong and offers **Keep the new one**, **Keep the old one** or **Train again**. With no old training, the first and last.

Cancel, closing the window or an error keeps the old training. The service is restarted in every case in which it was running before.

### Saying "open SARAH Settings"
Today the command parser drops everything up to the last "Sarah", which would leave only "settings" and do the wrong thing. It must instead start from the last "Sarah" that is followed by a command ("open", "launch", "start").

### Failure handling
| Situation | Behaviour |
|---|---|
| `systemctl` fails | the switch returns to its real state and the window shows the message |
| Damaged user settings file | SARAH shows a popup naming the problem; the window shows it and offers to reset to defaults |
| A nickname points to an app no longer installed | listed as "not installed", removable |
| Microphone busy or missing during retraining | the window says so; old training kept |

## Verification
- `pytest`: reading, merging and writing settings; task switches; service control (with a fake `systemctl`); voice list and playback calls (with fakes); retraining outcomes; the parser fix.
- On a real desktop: the window opens from the menu; each control survives closing and reopening it; all 7 voices play on Test; the listening and login switches match `systemctl`; retraining from the window works; "Sarah, open SARAH Settings" opens it.
- The owner judges the look and the voices, including that each voice matches its male or female label (some model cards do not say).

## Left to the builder
Window layout details and wording beyond the above, debounce timing, how the voice list is coded, the Piper Python calls, audio output library use.
