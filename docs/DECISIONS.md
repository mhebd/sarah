# Decisions

Dated 2026-12-27; 24 and 25, 2026-12-28; 26 to 28, 2026-12-29; from 29 on, 2026-12-30.

| # | Chosen | Rejected | Why | Who |
|---|---|---|---|---|
| 1 | Live voice training on the PC | Transcribing all speech (kept as fallback); Colab model training; cloud speech | Instant, local, like a phone assistant | Owner |
| 2 | Voice reply and popup | Popup only; a window | Hands-free feedback, little to build | Owner |
| 3 | No saved recordings | Keeping clips for testing | Not needed | Owner |
| 4 | Do not bring open apps to the front in the MVP (the extension of 24 came later) | A GNOME Shell add-on | Extra part to build and maintain | Owner |
| 5 | Professional document set; root documents at the root, the rest in `docs/` | Everything in one folder | Standard layout | Owner |
| 6 | Offline, Python, faster-whisper | Cloud services | Audio stays on the PC; runs on a CPU | Assistant, in approved design |
| 7 | Only desktop-menu apps can be launched | Running commands by voice | Safety | Assistant, in approved design |
| 8 | No licence file yet | Picking one now | Owner's choice if ever shared | Assistant, in approved design |
| 9 | Act only if the transcribed words include "Sarah"; wake match set more forgiving (`threshold_offset = -0.02`) | Voice match alone; transcribing all speech | Voice match alone can be weak for plain "Sarah" | Owner |
| 10 | One example sentence as the speech-to-text hint | A list of installed app names | On 42 computer-voice commands: 40 right against 27 | Assistant, measured |
| 11 | Plain "Sarah" on in `config.toml` | Off until it passes on voice match alone | Accidental wakes now do nothing | Assistant |
| 12 | Only one SARAH listens at a time | Allowing copies | Two copies answer every command twice | Assistant |
| 13 | The service gives up after 5 failures in 5 minutes | Restarting for ever | A missing microphone would pop up every 5 seconds | Assistant |
| 14 | No `HF_HUB_OFFLINE` in the service (planned) | Setting it | Apps SARAH opens would inherit it; the model is already loaded offline only | Assistant |
| 15 | Seven Piper voices, only freely reusable ones | Ryan, Alan and others that are non-commercial or unclear; the built-in `espeak-ng`; cloud voices | Natural, offline, and free to reuse | Owner chose natural; assistant chose the seven |
| 16 | Settings window in GTK 4 and libadwaita | A local web page; Qt | Looks like system Settings, nothing to install, no local server able to change the microphone | Assistant |
| 17 | A change is applied by restarting the service | A live link between window and service | Much less code for a few seconds saved | Assistant |
| 18 | A weak retraining is held until the owner chooses | Saving it and warning | A working training is never replaced by a worse one unasked | Assistant |
| 19 | Hide the desktop's microphone icon by labelling SARAH's stream as the system volume tool; off by default | A shell extension that removes the icon | Affects SARAH only; other apps stay marked | Owner asked; assistant chose the method |
| 20 | Tray icon only while listening, in its own process | An icon that stays with an off state | No icon then means not listening | Owner |
| 21 | A switch for the popup shown when an app opens; on by default | Switching off all popups | A failure must still be visible | Owner asked; assistant chose the scope |
| 22 | The .deb carries the Python libraries; each user downloads models and voices with `sarah setup` | Bundling the models; installing libraries while the package installs | No network or root code at install; smaller file | Assistant; owner asked for the package |
| 23 | Licence: GPL-3.0-or-later | MIT | Piper, which SARAH includes, is GPL-3.0 | Owner; assistant chose "or later" |
| 24 | Move windows with a small GNOME Shell extension of SARAH's own | A ready-made window extension; simulating keys | Wayland blocks other ways; it can do nothing but list and move | Owner asked; assistant chose the method |
| 25 | Opening on a workspace takes you there; moving leaves you where you are | Following both | An opened app is wanted now; a moved one is being put away | Assistant, in approved design |
| 26 | "Close Chrome" closes one window, the last used; "close all Chrome windows" closes them all | Closing all of them at once | A misheard command does less harm; the same rule as for moving | Assistant, in approved design |
| 27 | Close by asking, as clicking X | Ending the process | Apps can still ask about unsaved work | Assistant, in approved design |
| 28 | A source folder's extension wins over a packaged one | The packaged one always winning | SARAH is developed from the source folder with the package still installed | Owner asked to run from the project; assistant chose the method |
| 29 | Bangla replies with four speakers of Piper's `bn_BD-google-medium` | `espeak-ng`'s built-in Bangla | Natural, offline, same engine | Owner chose the four by ear |
| 30 | The language follows the chosen voice, and replies are translated in one place | A separate language setting; translating where each reply is written | One choice for the owner; nothing else in the code changes | Assistant |
| 31 | The speech-to-text hint gives examples of window commands too (replaces the single sentence of 10) | The one opening sentence of 10 | 45 commands in a Bangla-accented computer voice: 36 right against 29. 231 commands in the seven English voices: 221 right with either | Assistant, measured |
| 32 | Repair misheard words only where nothing else fits: "maxim…", "minim…" and "resto…" as the command word; "fast", "shaken", "chicken" and the like where a workspace or display is said, and "2" for "to" there, except when opening an app. Never guess "close" or "quit" | Fuzzy matching of whole commands; guessing every command word | A wrong close can lose work. With the hint of 31, the 45 accented commands went from 36 right to 44; the seven English voices from 221 of 231 to 228; no wrong action in either | Assistant, measured |
| 33 | "Move to first workspace", naming no window, moves the window in use, even if "to" is lost ("move first workspace") | Doing nothing | Only one window can be meant, and moving loses nothing | Assistant |
| 34 | Everyday commands that are low in risk: window sizes and sides, switching, workspaces, volume, players, brightness, dark mode, do not disturb, screenshot, lock, time, date, battery, timers, folders | Also shutdown, restart, sleep, Wi-Fi, Bluetooth, web sites, routines, dictation | A misheard or stranger's command must not lose work or send anything | Owner |
| 35 | An everyday command has to fit one of its forms exactly | Guessing near matches | Talk to a person called Sarah must not change the computer | Assistant, in approved design |
| 36 | "Go to X" switches only when X is an app's name or part of it, and is silent otherwise; "switch to X" takes no near miss either, but says when there is no such app | Fuzzy matching, as for opening | "Go to bed" is said to people | Assistant |
| 37 | Screenshots through the desktop portal | Through SARAH's extension | Any program in the session could then photograph the screen unasked; the portal asks your permission | Assistant, in approved design |
| 38 | Timers kept as end times in the runtime folder, looked at from the listening loop | Threads; systemd timers | Every settings change restarts SARAH | Assistant, in approved design |
| 39 | Volume with `wpctl`, players over MPRIS, brightness, dark mode and do not disturb through GNOME's own services and settings | Simulating media keys; changing themes | Already on the desktop, no shell, no new dependency | Assistant, in approved design |
| 40 | A folder opens when "folder" is said, or when no app or nickname is exactly that name | The folder always winning | "Open videos" keeps opening the Videos app | Assistant, in approved design |
| 41 | A labelled "Commands" button in the header bar of SARAH Settings opens a list of every command | A help page in the documents only; a list in the page itself | In view however far the window is scrolled, and usable while other settings are disabled | Owner asked for the button; assistant chose its place and layout |
| 42 | Dark mode changes the colour scheme only | Also changing the GTK and shell themes, as some desktops' own switch does | Themes are the user's choice and differ between desktops; so a theme that is dark by itself stays dark, and only apps that follow the system's dark style change | Assistant |
| 43 | "Resume" starts the players SARAH herself paused, remembered only while she runs | The first paused player by name | Otherwise "pause" then "resume" could start a video paused long ago; after a restart the first paused player is taken | Assistant |
| 44 | The recogniser's hint stays as it was; a few misheard whole phrases are put right instead | A hint with some of the new commands added, or with them in place of older ones | Measured on 868 synthetic clips: each other hint heard 6 more of the 290 new-command clips but 5 or 6 fewer of the 578 earlier ones. The repairs raise the new ones from 247 to 264 (on the clips they were chosen from) with no new wrong action; never for close, lock or mute | Assistant |
| 45 | The recogniser searches with beam size 5, still with `base.en` | Beam size 1; `small.en` | On computer voices with a Bangla accent, 128 fresh commands: 95 right against 86, no wrong action, no measurable extra delay (0.7 s) or memory; level on earlier clips. `small.en` got 96 to 99 but takes 1.9 s and about 260 MB more, and with beam 5 makes commands out of plain noise (37 of 96 noise clips would have moved a window) | Owner |
| 46 | Corrections: a whole misheard phrase stands for a command. Only for what is no command, applied once, never close or quit; kept in the settings file as nicknames are | Matching near phrases or single words; letting a correction override a command | A correction must not change anything that works, and a misheard close can lose work | Owner, in approved design |
| 47 | The "Heard:" popup's Teach button is `notify-send --action`, waited for in a thread and tied to SARAH with `setpriv --pdeathsig`; it starts Settings directly with `--teach=TEXT` | A D-Bus service or a helper program; `gtk-launch`, which cannot pass an option | No new program left running and nothing on disk; what was heard stays in the popup and the dialog until Add is pressed | Assistant, in approved design |
