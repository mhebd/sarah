# Teaching SARAH what she misheard: design

Approved by the owner on 2026-12-30, after a measurement of a larger model (below).

## Hearing: beam size 5
`base.en` stays, with `beam_size=5` in place of 1. Measured on computer voices with a Bangla accent, 128 fresh commands: 95 right against 86, with no wrong action, and no measurable extra delay (0.7 s) or memory. On earlier clips the two are level. `small.en` got 96 to 99 but takes 1.9 s, about 260 MB more, and with beam 5 invents commands out of plain noise (37 of 96 noise clips would have moved a window).

## Corrections
A list in SARAH Settings: "when SARAH hears *mix song*, understand *next song*".

- Kept in the user's `config.toml` as a `[corrections]` table, as nicknames are in `[aliases]`.
- Used only when what was heard is not a command by itself. The whole phrase after "Sarah" must match, whatever its capitals and punctuation, and "please" and the like are ignored as elsewhere. Applied once: what it leads to is not looked up again. So a correction can never change a command that already works.
- "Understand" must be a command, typed without "Hey Sarah" (with it is accepted and the name dropped). It is never a close or quit, nor cancelling reminders: a misheard one can lose something. This is checked when saving, and again when used, as the file can be edited by hand; an entry that does not pass is ignored, and does not stop SARAH.
- What was heard is refused if it is empty, is a command already ("SARAH already understands that"), or was taught before with another meaning (saving replaces it, as nicknames do).
- App names that are misheard are nicknames already: "couldn't find *for fox*" is put right by the nickname "for fox". The Settings text says so.

## From the popup
The "Heard: ..." popup gets a button "Teach" ("শেখান" when replies are in Bangla). It opens SARAH Settings with the add dialog and what was heard already filled in, as the text of a popup cannot be copied. Heard text is kept only in the popup and that dialog, and saved only if the user presses Add.

- `notify-send --action` waits for an answer, so it runs outside the audio loop, which must never wait for it. Only the newest such popup has a live button; an older waiting one is ended, and one never lasts longer than 10 minutes.
- Settings is started with a fixed argument list, the heard text being one argument (`--teach=TEXT`), never a shell. If the window is already open, the dialog opens in it.
- Where the button cannot be offered (an older `notify-send`), the plain popup is shown as today.
- With `--explain`, "Ignored, no 'Sarah' heard" popups get no button.
