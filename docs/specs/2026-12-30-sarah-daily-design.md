# Daily tasks: design

Approved by the owner on 2026-12-30: routines, websites, reminders, notes and sums.

SARAH herself still makes no network call and runs no shell. Commands are spoken in English; replies are in English or Bangla.

## Websites
- "open YouTube": opens an address from the user's own list in the default browser. `[websites]` in the config: name -> address. A few common ones are there from the start (YouTube, Gmail, Facebook, GitHub, WhatsApp; not Google, which would take "open Google" from Google Chrome), and the list is edited in Settings.
- Order for "open X": an app or nickname called exactly X; then a folder; then a website called exactly X; then an app that matches loosely, as today. With the word "website" or "site" after it, always the website.
- Only `http` and `https` addresses with a host, no user name or password in them, checked when saved and when used. An address typed without a scheme gets `https://`. Nothing heard is ever put into an address.
- With a workspace or display: not supported; "open YouTube on second workspace" looks for an app, as folders do.
- Switch: `open_apps`. Replies: "Opening YouTube", "I couldn't open YouTube".

## Routines
- A phrase the user chooses, and up to 10 commands, each written as it would be said: "start work" -> "open Chrome on first workspace", "open Terminal on second workspace", "volume 30". `[routines]` in the config: phrase -> list of commands.
- Runs when the whole phrase after "Sarah" matches exactly (as corrections compare phrases). The user's own phrase comes before everything else SARAH knows, but one that already does something (an app is really called that, "mute", "lock the screen") is refused when saved. One saved earlier keeps working if an app of that name is installed later; a fixed command such as "mute", written by hand as a phrase, stays the command.
- Any command is allowed as a step, also closing an app, since the user wrote it down; not another routine, not SARAH Settings, not a note without its text, and not an action on "this window" after a step that opens a website or folder (unless an app is opened or switched to in between), as that window cannot be told. Steps that are no command are refused when saved, naming the step; found later (edited by hand, an app removed) they are skipped and reported.
- Says "Starting {phrase}" once ("{phrase} শুরু করছি"), then does the steps in order without a reply for each; at the end only the problems are said, each once. Every step obeys its own switch.
- A correction may lead to a routine, but not to one that closes something or cancels reminders.

## Reminders
- "remind me at 5 to call Rahim", "at 5:30 PM", "tomorrow at 9", "tomorrow at 9 AM", "in 20 minutes", "in an hour"; the time may come last: "remind me to call Rahim at 5".
- Also "after 10 minutes", "10 minutes later" and "five minutes from now". "at" may be left out before a time with AM, PM or a colon ("remind me 5 PM to call Rahim", "call Rahim tomorrow 9 AM"), so "buy 5 eggs" still asks when. Said last without "at", a time after "to", "for", "before" and the like is part of the text ("move the meeting to 5 PM"), and SARAH asks when.
- Days: "today", "tomorrow", "day after tomorrow" and days of the week. "on Friday at 5" or "Friday at 5 PM" is the coming Friday, or today if it is Friday and the time is still ahead; "next Friday" is never today. The reply names the day, so a mistake is heard. A date such as "on 5 January", or "next week", is not read: SARAH asks when.
- Nothing repeats. "every day", "daily", "every Monday", "every hour" and the like, beside the time or at either end, get "I can't repeat a reminder yet". "take my daily medicine at 9" is one reminder.
- An hour without AM or PM means the next time it is that hour between 6 in the morning and midnight; a bare 12 is noon ("12 AM" and "midnight" are midnight). The reply names what was understood, so a mistake is heard: "I'll remind you today at 5:00 PM: call Rahim".
- When due: said, a sound, and a popup that stays until closed: "Reminder: call Rahim". If SARAH or the computer was off, soon after she starts, with the time it was for.
- "what are my reminders" (the next three, and how many more), "cancel my reminders" (all), "cancel the last reminder" (the one added last).
- Kept in `~/.local/share/sarah/reminders.json` (mode 600, written atomically), over logout and restart; removed once announced. At most 100, at most 200 characters each, at most a year ahead. The text keeps the capitals the recogniser gave it.

## Notes
- "take a note buy milk and eggs" (also "make a note", "note down", "write down", and ": " or "that" after it): added in one go.
- "take a note" alone (also "make a note of this", "note this down"): SARAH says "Go ahead", then takes down what is said next, without needing her name, until 2 seconds of silence or 60 seconds. Nothing said within 8 seconds: "I didn't hear a note". "Never mind" or "cancel" as the whole note drops it.
- A note or reminder said in one go may be longer than a command (8 seconds). If SARAH is still hearing speech when that runs out, and what she has read so far begins a note or a reminder, she records on until 2 seconds of silence or 60 seconds in all, then reads the whole once and carries it out. A note's words are read without the command hint; if her name or the request is lost that way, it is read with the hint instead. Anything else is acted on at 8 seconds as before.
- Added to `SARAH notes.md` in the user's Documents folder (home if there is none) as a line with the date and time. Only ever added to, never rewritten; mode 600 when created. Reply: "Noted: buy milk and eggs".
- "open my notes" opens that file with the default app; if there is none: "There are no notes yet".

## Sums
- "what is 15 percent of 2400", "what's 12 times 8", "how much is 100 divided by 4", "calculate 25 plus 17 minus 3", "square root of 144", "5 squared". Digits, decimals, thousands commas and number words up to 999,999,999; the signs the recogniser writes (+ - x × * / ÷ %). As said in Bangladesh, "12 into 8" is 12 times 8 (the reply says "times", so it is heard), and "equals" or "equal to" at the end is ignored.
- Ordinary precedence, own small parser, never `eval`. Reply: "15 percent of 2400 is 360"; at most four decimals; "You can't divide by zero"; a result past 10^15: "That number is too big".
- Anything else after "what is" is not a command, as today.

## Switches
New: `notes` "Notes and reminders". `answers` becomes "Time, battery, timers and sums". Websites belong to `open_apps`. Routines need no switch: their steps have theirs.

## Heard text on disk
Until now only a correction could store heard text. Notes and reminders are heard text saved because the user asked for exactly that. SECURITY.md says so. Nothing else is stored, and none of it is logged.

## Parts
| Module | Job |
|---|---|
| `sarah/numbers.py` | spoken numbers and times of day (used by sums and reminders) |
| `sarah/sums.py` | the calculator |
| `sarah/reminders.py` | when, storing, what is due |
| `sarah/notes.py` | adding to and opening the notes file |
| `sarah/websites.py` | checking and opening an address |
| `sarah/routines.py` | the rules for a routine |
| `config.py`, `settings_model.py`, `settings_window.py` | the two lists |
| `intent.py`, `assistant.py`, `tasks.py`, `replies.py`, `examples.py`, `__main__.py` | joining up |
