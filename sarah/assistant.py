"""The main loop: wait for the wake phrase, take the command, carry it out."""

from collections.abc import Callable
from dataclasses import dataclass
from queue import SimpleQueue
from time import monotonic
from typing import TYPE_CHECKING, Literal

import numpy as np

from sarah.apps import SETTINGS_APP
from sarah.audio import FRAME, SAMPLE_RATE, RingBuffer
from sarah.battery import BatteryWarning
from sarah.feedback import Gathered
from sarah.folders import Folder, is_folder_name
from sarah.intent import (
    THIS_WINDOW,
    Parsed,
    Refused,
    clean_name,
    correction,
    has_wake_name,
    is_command,
    is_dropped_note,
    is_settings_request,
    parse,
    phrase,
)
from sarah.notes import NOT_HEARD, Notes
from sarah.notes import NOT_SAVED as NOTE_NOT_SAVED
from sarah.outcome import Outcome
from sarah.reminders import Reminder, Reminders
from sarah.routines import Routine, correction_to_routine, find_routine
from sarah.sums import answer
from sarah.tasks import (
    ANSWERS,
    BATTERY_WARNING,
    CLOSE_APPS,
    DESKTOP,
    GUESS,
    MOVE_WINDOWS,
    NOTES,
    OPEN_APPS,
    RADIOS,
    SOUND,
    WINDOW_SIZE,
    Task,
    is_on,
)
from sarah.teach import ANSWER_S
from sarah.timers import Timers
from sarah.websites import asks_for_website, find_website
from sarah.windows import NEW_WINDOW_S, WindowsUnavailable, no_window

if TYPE_CHECKING:
    from sarah.sounds import Guess

PREROLL_S = 2.0
TIMER_CHECK_S = 1.0
BATTERY_CHECK_S = 60.0
# a note said after "take a note"
NOTE_START_S = 8.0  # nothing said by then: there is no note
NOTE_SILENCE_S = 2.0  # quiet that ends it
NOTE_LONGEST_S = 60.0
NOTE_DEAF_S = 0.3  # the end of SARAH's own "Go ahead" may still be coming in
NOTE_LEAD_S = 1.0  # quiet kept before the first words
NOTE_SPEECH = 3  # frames of speech, gaps of one aside, before a note counts as begun: a knock is not one
ROUTINE_WAIT_S = 30.0  # in all, for the windows of the apps a routine opens: she is deaf meanwhile
STOPPED_WAITING = "I stopped waiting for windows, so some were not moved"
# also what happens on the lock screen, where GNOME switches extensions off
NO_EXTENSION = "I can't control windows right now. If the screen is not locked, run SARAH's install-service again, then log out and in"
# commands on one app's window, or the one in use: the switch for each and the reply when it worked
WINDOW_COMMANDS = {
    "close": (CLOSE_APPS, "Closing {}"),
    "minimize": (WINDOW_SIZE, "Minimizing {}"),
    "maximize": (WINDOW_SIZE, "Maximizing {}"),
    "restore": (WINDOW_SIZE, "Restoring {}"),
    "shrink": (WINDOW_SIZE, "Making {} small"),
    "move": (MOVE_WINDOWS, "Moving {}"),
    "tile": (MOVE_WINDOWS, "Moving {}"),
    "switch": (MOVE_WINDOWS, "Switching to {}"),
}
SYSTEM_COMMANDS = {
    "volume": SOUND, "media": SOUND,
    "brightness": DESKTOP, "dark_mode": DESKTOP, "quiet": DESKTOP, "screenshot": DESKTOP, "lock": DESKTOP,
    "wifi": RADIOS, "bluetooth": RADIOS,
    "time": ANSWERS, "date": ANSWERS, "battery": ANSWERS, "disk": ANSWERS, "memory": ANSWERS, "computer": ANSWERS,
    "timer": ANSWERS, "cancel_timer": ANSWERS, "timer_left": ANSWERS, "sum": ANSWERS,
    "reminder": NOTES, "reminders": NOTES, "cancel_reminders": NOTES,
    "note": NOTES, "open_notes": NOTES,
}
# their answers are always shown in a popup
QUESTIONS = {"time", "date", "battery", "disk", "memory", "computer", "timer_left", "sum", "reminders"}
# what a misheard command may be guessed as: never closing, locking, muting, cancelling, notes,
# reminders, timers, sums or numbers. Volume and brightness only up or down.
GUESSABLE = {
    "open", "switch", "minimize", "maximize", "restore", "shrink", "move", "tile", "workspace", "desktop",
    "media", "volume", "brightness", "dark_mode", "quiet", "wifi", "bluetooth", "screenshot",
    "time", "date", "battery", "disk", "memory", "computer", "timer_left", "reminders", "open_notes",
}
NEVER_SURE = {"wifi", "bluetooth"}  # asked about, even when the guess is sure


@dataclass(frozen=True)
class _Question:
    """A guess asked about: the command it would carry out, and when it was asked."""

    command: Parsed
    asked_at: float


@dataclass(frozen=True)
class Actions:
    """What SARAH does to the computer besides apps and windows; tests pass fakes."""

    volume: Callable[[str, int | None], Outcome]
    media: Callable[[str], Outcome]
    brightness: Callable[[str, int | None], Outcome]
    dark_mode: Callable[[bool], Outcome]
    quiet: Callable[[bool], Outcome]  # do not disturb
    wifi: Callable[[bool], Outcome]
    bluetooth: Callable[[bool], Outcome]
    screenshot: Callable[[], Outcome]
    lock: Callable[[], Outcome]
    time: Callable[[], Outcome]
    date: Callable[[], Outcome]
    battery: Callable[[], Outcome]
    disk: Callable[[], Outcome]  # how full it is
    memory: Callable[[], Outcome]
    computer: Callable[[], Outcome]  # disk, memory and battery in one reply
    timers: Timers
    find_folder: Callable[[str], Folder | None]
    open_folder: Callable[[Folder], bool]
    open_website: Callable[[str], bool] | None = None  # in the default browser
    reminders: Reminders | None = None
    notes: Notes | None = None
    battery_warning: BatteryWarning | None = None


def _needs_windows(command) -> bool:
    """Whether a step of a routine acts on windows or changes the workspace."""
    if command.kind == "open":
        return bool(command.workspace or command.display)
    return command.kind in WINDOW_COMMANDS or command.kind in ("desktop", "workspace")


def _task_of(kind: str) -> Task | None:
    """The switch that covers a command of this kind."""
    if kind == "open":
        return OPEN_APPS
    if kind == "workspace":
        return MOVE_WINDOWS
    if kind == "desktop":
        return WINDOW_SIZE
    if kind in WINDOW_COMMANDS:
        return WINDOW_COMMANDS[kind][0]
    return SYSTEM_COMMANDS.get(kind)


def _frames(seconds: float) -> int:
    return round(seconds * SAMPLE_RATE / FRAME)


class Assistant:
    """Fed one frame at a time. Never prints or logs what was heard."""

    def __init__(
        self, wake, is_speech, transcribe, find_app, launch, feedback, flush, config,
        report=lambda event: None, explain: bool = False, open_settings=lambda: False, windows=None,
        actions: Actions | None = None, transcribe_note=None, clock: Callable[[], float] = monotonic,
        guess: "Callable[[str], Guess | None] | None" = None,
    ):
        self._clock = clock
        self._guess_heard = guess  # what sarah.sounds makes of a misheard command; None: no guessing
        self._question: _Question | None = None  # the newest guess asked about
        self._yes: SimpleQueue = SimpleQueue()  # questions "Yes" was pressed for, from the popup's thread
        self._wait_left: float | None = None  # for windows, in all, while a routine runs
        self._windows = windows
        self._actions = actions
        self._unchecked = 0  # idle frames since the timers and reminders were last looked at
        self._battery_at = clock()  # when the battery is next looked at; at once after a start
        self._wake = wake
        self._config = config
        self._open_settings = open_settings
        self._is_speech = is_speech
        self._transcribe = transcribe
        self._transcribe_note = transcribe_note or transcribe
        self._note_next = False  # "Go ahead" has been said
        self._long: str | None = None  # a note or reminder still being said past the longest command
        self._find_app = find_app
        self._launch = launch
        self._feedback = feedback
        self._flush = flush
        self._report = report
        self._explain = explain
        self._silence = _frames(config.silence_s)
        self._timeout = _frames(config.command_timeout_s)
        self._longest = _frames(config.max_command_s)
        self._preroll = RingBuffer(PREROLL_S)
        self.state: Literal["idle", "capturing", "dictating"] = "idle"

    def feed(self, frame: np.ndarray) -> None:
        speaking = self._is_speech(frame)
        if self.state == "idle":
            if not self._yes.empty() and self._answered_yes():
                return
            self._unchecked += 1
            if self._unchecked >= _frames(TIMER_CHECK_S):
                self._unchecked = 0
                if self._announce():
                    return
            self._preroll.add(frame)
            phrase = self._wake.process(frame, speaking)
            if phrase:
                self._report(f"woke: {phrase}")
                self.state = "capturing"
                self._audio = [self._preroll.get()]
                self._elapsed = self._quiet = 0
                self._fresh = True  # speech not yet transcribed
            return

        if self.state == "dictating":
            self._take_note(frame, speaking)
            return

        self._audio.append(frame)
        self._elapsed += 1
        if speaking:
            self._quiet, self._fresh = 0, True
        else:
            self._quiet += 1
        if self._long:
            if self._quiet >= _frames(NOTE_SILENCE_S) or self._elapsed >= _frames(NOTE_LONGEST_S):
                self._read_whole()
            return
        too_long = self._elapsed >= self._longest
        if self._fresh and (self._quiet >= self._silence or too_long):
            self._act()
        elif too_long or (not self._fresh and self._elapsed >= self._timeout):
            self._report("no command followed")
            self._finish()

    def _announce(self) -> bool:
        """Say which timers have ended, whether the battery is low and which reminders are due.

        With one sound, as the voice may be off. Looked at only between commands. Timers and
        reminders come whatever the switches say: they were set while on.
        """
        if not self._actions:
            return False
        ended = self._actions.timers.due()
        low = self._low_battery()
        due = self._actions.reminders.due() if self._actions.reminders else []
        if not (ended or low or due):
            return False
        self._feedback.chime()
        if ended:
            self._report("a timer ended")
            for message in ended:
                self._feedback.say(message)
        if low:
            self._report("the battery is low")
            self._feedback.say(low)
        if due:
            self._report("a reminder is due")
            self._feedback.remind(due)
        self._flush()  # SARAH must not hear herself
        self._finish()
        return True

    def _low_battery(self) -> str | None:
        """The warning, if it is switched on and due. The battery is looked at once a minute."""
        warning = self._actions.battery_warning
        if not (warning and is_on(self._config, BATTERY_WARNING)) or self._clock() < self._battery_at:
            return None
        self._battery_at = self._clock() + BATTERY_CHECK_S
        return warning.due()

    def _act(self) -> None:
        """Read what has been said, and carry it out unless it is still being said."""
        text = self._transcribe(np.concatenate(self._audio))
        # cut off by the longest length, not by a pause
        if self._quiet < self._silence and (kind := self._open_ended(text)):
            self._long = kind
            self._report("a long command: listening on")
            return
        self._take_command(text)

    def _open_ended(self, text: str) -> str | None:
        """"note" or "reminder" if `text` begins one, whose words may go on for long."""
        if not (self._actions and is_on(self._config, NOTES) and has_wake_name(text)):
            return None
        kind = parse(text).kind
        wanted = {"note": self._actions.notes, "reminder": self._actions.reminders}
        return kind if wanted.get(kind) else None

    def _read_whole(self) -> None:
        """A long note or reminder has ended: read all of it, once, and carry it out."""
        kind, self._long = self._long, None
        audio = np.concatenate(self._audio)
        if kind == "note":
            text = self._transcribe_note(audio)  # without the command hint, as a dictated note
            if not (has_wake_name(text) and parse(text).kind == "note"):
                text = self._transcribe(audio)  # her name or the request was lost without it
        else:
            text = self._transcribe(audio)
        self._take_command(text)

    def _take_command(self, text: str) -> None:
        if not has_wake_name(text):
            self._report("ignored: the words did not include 'Sarah'")
            if self._explain:
                self._feedback.notify(f"Ignored, no 'Sarah' heard: {text}")
            self._finish()
            return

        if self._question is not None:  # a newer command makes a question about a guess out of date
            self._question = None
            self._feedback.drop_question()
        command = parse(text)
        if command.kind == "only_wake":
            if self._elapsed < self._timeout:
                self._fresh = False  # wait for more speech
                return
            self._report("no command followed")
            self._finish()
            return

        # the user's own phrase comes first, then a command of SARAH's, then a correction
        routine = find_routine(text, self._config.routines, self._find_app, self._config.websites)
        if routine is None and not is_command(command, self._is_app):
            meant = self._corrected(text)
            if isinstance(meant, Routine):
                routine = meant
            else:
                command = meant or command
        if routine:
            self._run_routine(routine)
        else:
            self._heard(command, text)
        self._flush()  # drop what the microphone picked up while replying
        if self._note_next:
            self._await_note()
        else:
            self._finish()

    def _heard(self, command: Parsed, text: str) -> None:
        """Carry out `command`. When nothing fits, a guess at what was misheard comes first."""
        guessed = self._misheard(command, text)
        if guessed is None:
            self._do(command, text)
            return
        meant, sure, said = guessed
        if sure:
            self._report("guessing a misheard command")
            self._do(meant)
        else:
            self._ask(meant, said, text)

    def _misheard(self, command: Parsed, text: str) -> tuple[Parsed, bool, str] | None:
        """What the words are guessed to mean, whether surely, and the guess as text; None to do as before.

        Only when nothing fits: not a command, or one on a name SARAH cannot find.
        """
        if self._guess_heard is None or not is_on(self._config, GUESS):
            return None
        if is_command(command, self._is_app) and (command.kind not in GUESSABLE or not self._unfound(command)):
            return None  # a command SARAH understands is never guessed about, unless it names what she cannot find
        guessed = self._guess_heard(phrase(text))
        if guessed is None:
            return None
        meant = parse(f"Sarah, {guessed.said}")
        if not self._may_guess(meant):
            return None
        return meant, guessed.sure and meant.kind not in NEVER_SURE, guessed.said

    def _may_guess(self, command: Parsed) -> bool:
        """Whether a guessed command may be carried out or asked about: of a kind that may be guessed,
        with its switch on, and naming what SARAH can find."""
        kind = command.kind
        if not (is_on(self._config, GUESS) and kind in GUESSABLE):
            return False
        if kind in ("volume", "brightness") and (command.option not in ("up", "down") or command.amount is not None):
            return False
        task = _task_of(kind)
        if task is None or not is_on(self._config, task) or (kind in SYSTEM_COMMANDS and not self._actions):
            return False
        return not self._unfound(command)

    def _unfound(self, command: Parsed) -> bool:
        """Whether the app, folder or website that `command` names is one "I couldn't find" would be said for.

        Looks only: nothing is opened, and nothing is said.
        """
        said = command.name
        if command.kind == "open":
            if is_settings_request(said):
                return False
            if not self._actions or command.workspace or command.display:
                return self._find_app(said) is None
            if asks_for_website(said):
                return self._website(said) is None
            name = said.removeprefix("my ")
            asked = name.endswith(" folder")
            name = name.removesuffix(" folder")
            if is_folder_name(name) and not self._is_called(said):
                if not asked and self._is_called(name):
                    said = name
                elif self._actions.find_folder(name) is not None:
                    return False
                elif asked:
                    return True
                else:
                    said = name
            return self._website(said) is None and self._find_app(said) is None
        if command.kind in WINDOW_COMMANDS and said not in THIS_WINDOW and not is_settings_request(said):
            return self._find_app(said, command.kind in ("close", "switch")) is None
        return False

    def _ask(self, meant: Parsed, said: str, text: str) -> None:
        """A popup asks whether `said` is meant. No voice: and nothing is done until "Yes"."""
        self._report("asking about a guess")
        question = self._question = _Question(meant, self._clock())
        self._feedback.notify(f"Did you mean: {said}?", teach=text, yes=lambda: self._yes.put(question))

    def _answered_yes(self) -> bool:
        """Carry out the guess that "Yes" was pressed for, if it is still the newest, not too old, and allowed.

        Called only when idle, in the main loop. Whether a command was carried out.
        """
        pressed = None
        while not self._yes.empty():
            pressed = self._yes.get_nowait()
        question = self._question
        if pressed is None or pressed is not question or self._clock() - question.asked_at > ANSWER_S:
            return False
        self._question = None  # answered, whatever comes of it
        if not self._may_guess(question.command):
            self._report("guess: not done")
            return False
        self._report("carrying out a guess")
        self._do(question.command)
        self._flush()  # drop what the microphone picked up while replying
        self._finish()
        return True

    def _await_note(self) -> None:
        self._note_next = False
        self._wake.reset()
        self._preroll.clear()
        self._audio = []
        self._elapsed = self._quiet = self._spoken = 0
        self.state = "dictating"

    def _take_note(self, frame: np.ndarray, speaking: bool) -> None:
        """One frame of a note: it needs no name, and ends with a longer quiet than a command."""
        self._elapsed += 1
        if self._elapsed <= _frames(NOTE_DEAF_S):
            return
        self._audio.append(frame)
        self._quiet = 0 if speaking else self._quiet + 1
        self._spoken += speaking
        if self._quiet > 1 and self._spoken < NOTE_SPEECH:
            self._spoken = 0  # knocks apart from each other do not add up
        if self._spoken >= NOTE_SPEECH:
            if self._quiet >= _frames(NOTE_SILENCE_S) or self._elapsed >= _frames(NOTE_LONGEST_S):
                self._save_note(self._transcribe_note(np.concatenate(self._audio)))
        elif self._elapsed >= _frames(NOTE_START_S) and self._quiet > 1:
            self._save_note("")
        elif not self._spoken:
            del self._audio[: -_frames(NOTE_LEAD_S)]

    def _save_note(self, text: str) -> None:
        text = text.strip().rstrip(" .,;:")
        if is_dropped_note(text):
            self._report("the note was dropped")
            self._feedback.say("OK, no note")
        elif not any(character.isalnum() for character in text):
            self._report("no note was heard")
            self._feedback.say(NOT_HEARD.reply)
        else:
            self._add_note(text)
        self._flush()
        self._finish()

    def _do(self, command, text: str = "", settle: bool = False) -> None:
        """Carry out one command. `settle`: wait for the window of an app it opens."""
        if command.kind == "open" and is_settings_request(command.name):
            # before the task switches, so there is always a way back to them by voice
            if self._open_settings():
                self._report("opening SARAH Settings")
                self._feedback.opened("Opening SARAH Settings")
            else:
                self._report("could not open SARAH Settings")
                self._feedback.say("I couldn't open SARAH Settings")
        elif command.kind == "open" and not is_on(self._config, OPEN_APPS):
            self._report("opening apps is off")
            self._feedback.say(OPEN_APPS.off_reply)
        elif command.kind == "open":
            self._open(command, settle)
        elif command.kind in WINDOW_COMMANDS and is_command(command, self._is_app):
            self._on_window(command)
        elif command.kind == "desktop":
            self._on_desk(command, WINDOW_SIZE, "Showing the desktop", lambda: self._windows.show_desktop())
        elif command.kind == "workspace":
            self._go(command)
        elif command.kind in SYSTEM_COMMANDS and self._actions:
            self._system(command)
        else:
            self._report("not a command")
            self._feedback.notify(f"Heard: {text}", teach=text)

    def _run_routine(self, routine: Routine) -> None:
        """Its steps in order, with one reply at the start and only what has to be heard at the end."""
        self._report("running a routine")
        self._feedback.opened(f"Starting {routine.name}")
        feedback, gathered = self._feedback, Gathered()
        self._feedback = gathered
        self._wait_left = ROUTINE_WAIT_S
        try:
            commands = [step.command for step in routine.steps]
            for i, command in enumerate(commands):
                self._do(command, settle=any(map(_needs_windows, commands[i + 1 :])))
            for said, _ in routine.skipped:
                gathered.say(f"I skipped “{said}”")
        finally:
            self._feedback, self._wait_left = feedback, None
        for message, popup in gathered.said.items():
            feedback.say(message, **({"popup": popup} if popup else {}))

    def _is_app(self, name: str) -> bool:
        """Whether this is an app's name or part of it, as "go to" needs."""
        return self._find_app(name, True) is not None

    def _corrected(self, text: str):
        """The command or routine the user taught for this, or None. It is not looked up again."""
        said, found = phrase(text), None
        config = self._config
        for heard, understand in config.corrections.items():
            if phrase(heard) != said:
                continue
            try:
                to = correction_to_routine(heard, understand, config.routines, self._find_app, config.websites)
                found = to[1] if to else correction(heard, understand, self._is_app)[2]
            except Refused:  # the file can be edited by hand
                pass
        if found:
            self._report("using a correction")
        return found

    def _find(self, name: str, exact: bool = False):
        app = self._find_app(name, exact)
        if app is None:
            self._report("no matching app")
            self._feedback.say(f"I couldn't find {name}")
        return app

    def _open(self, command, settle: bool = False) -> None:
        name = command.name
        # with a workspace or display asked for, it is an app: folder and website windows are not placed
        if self._actions and not (command.workspace or command.display):
            if asks_for_website(name):
                self._website_asked_for(name)
                return
            name = self._unless_folder(name)
            if name is not None:
                name = self._unless_website(name)
            if name is None:
                return
        app = self._find(name)
        if app is None:
            return
        placing = bool(command.workspace or command.display)
        allowed = placing and is_on(self._config, MOVE_WINDOWS)
        before = None
        if (allowed or (settle and not placing)) and self._windows:
            try:
                before = self._windows.snapshot()  # so that the new window can be told apart
            except WindowsUnavailable:
                pass
        if not self._launch(app):
            self._report(f"could not open {app.name}")
            self._feedback.say(f"I couldn't open {app.name}")
            return
        self._report(f"opening {app.name}")
        self._feedback.opened(f"Opening {app.name}")
        if not placing:
            if before is not None:
                self._wait_for_window(app, before)
            return
        if not allowed:
            self._feedback.say(MOVE_WINDOWS.off_reply)
            return
        problem = NO_EXTENSION
        if before is not None:
            try:
                problem = self._place(app, before, command.workspace, command.display)
            except WindowsUnavailable:
                pass
        if problem:
            self._report("could not place the window")
            self._feedback.say(problem)

    def _wait_for_window(self, app, before) -> None:
        """Until the app's window is there, so that a later step finds it, and on this workspace.

        Nothing is moved; a window that never comes is for that step to report.
        """
        try:
            self._place(app, before, None, None)
        except WindowsUnavailable:
            pass

    def _place(self, app, before, workspace: int | None, display: str | None) -> str | None:
        """`Placer.place_new`, within what a routine has left to spend waiting for windows."""
        if self._wait_left is None:
            return self._windows.place_new(app.id, app.name, before, workspace, display)
        if self._wait_left <= 0:
            return STOPPED_WAITING
        limit = {} if self._wait_left >= NEW_WINDOW_S else {"wait": self._wait_left}
        started = self._clock()
        try:
            problem = self._windows.place_new(app.id, app.name, before, workspace, display, **limit)
        finally:
            self._wait_left -= self._clock() - started
        return STOPPED_WAITING if limit and problem == no_window(app.name) else problem

    def _is_called(self, words: str) -> bool:
        """Whether an app has exactly this name or nickname."""
        app = self._find_app(words, True)
        nicknames = {clean_name(nickname.casefold()) for nickname in self._config.aliases}
        return bool(app) and (app.name.casefold() == words or words in nicknames)

    def _unless_folder(self, said: str) -> str | None:
        """Open the folder meant by `said` and return None, or return the app name to look for."""
        name = said.removeprefix("my ")
        asked = name.endswith(" folder")
        name = name.removesuffix(" folder")
        if not is_folder_name(name):
            return said
        if self._is_called(said):  # as said, "my" and all
            return said
        if not asked and self._is_called(name):
            return name
        folder = self._actions.find_folder(name)
        if folder is None:
            if not asked:
                return name
            self._report("no such folder")
            self._feedback.say(f"I couldn't find {name}")
        elif self._actions.open_folder(folder):
            self._report(f"opening {folder.name}")
            self._feedback.opened(f"Opening {folder.name}")
        else:
            self._report(f"could not open {folder.name}")
            self._feedback.say(f"I couldn't open {folder.name}")
        return None

    def _website(self, said: str) -> tuple[str, str] | None:
        """The name and address of the website called `said`, with or without "my"."""
        if self._actions.open_website is None:
            return None
        websites = self._config.websites
        return find_website(said, websites) or find_website(said.removeprefix("my "), websites)

    def _website_asked_for(self, said: str) -> None:
        """"website" or "site" followed the name, so no app or folder is meant."""
        if found := self._website(said):
            self._open_website(*found)
        else:
            self._report("no such website")
            self._feedback.say(f"I couldn't find {said.removeprefix('my ')}")

    def _unless_website(self, said: str) -> str | None:
        """Open the website meant by `said` and return None, or return the app name to look for."""
        found = self._website(said)
        if found is None:
            return said
        # an app or nickname of exactly that name comes first; one that only matches loosely does not
        for name in dict.fromkeys((said, said.removeprefix("my "))):
            if self._is_called(name):
                return name
        self._open_website(*found)
        return None

    def _open_website(self, name: str, address: str) -> None:
        if self._actions.open_website(address):
            self._report("opening a website")  # not which: the list is the user's own
            self._feedback.opened(f"Opening {name}")
        else:
            self._report("could not open a website")
            self._feedback.say(f"I couldn't open {name}")

    def _allowed(self, task) -> bool:
        if is_on(self._config, task):
            return True
        self._report(f"{task.key} is off")
        self._feedback.say(task.off_reply)
        return False

    def _on_window(self, command) -> None:
        task, reply = WINDOW_COMMANDS[command.kind]
        if not self._allowed(task):
            return
        app_id, name = None, "this window"
        if command.name not in THIS_WINDOW:
            # "close the Terminal tab" must not close Terminal, nor "go to bed" switch to anything
            exact = command.kind in ("close", "switch")
            app = SETTINGS_APP if is_settings_request(command.name) else self._find(command.name, exact)
            if app is None:
                return
            app_id, name = app.id, app.name

        def do():
            if command.kind == "move":
                return self._windows.move(app_id, name, command.workspace, command.display)
            if command.kind == "tile":
                return self._windows.tile(app_id, name, command.option)
            if command.kind == "switch":
                return self._windows.switch(app_id, name)
            return self._windows.act(command.kind, app_id, name, command.every)

        self._carry_out(command.kind, reply.format(name), do)

    def _on_desk(self, command, task, reply: str, do) -> None:
        """A window command that names no app."""
        if self._allowed(task):
            self._carry_out(command.kind, reply, do)

    def _go(self, command) -> None:
        if not self._allowed(MOVE_WINDOWS):
            return
        step = {"next": 1, "previous": -1}.get(command.option, 0)
        number = command.workspace
        if number and self._windows:
            try:
                number = self._windows.workspace_there(number)  # so that the reply names it
            except WindowsUnavailable:
                pass  # said when going fails
        where = f"the {command.option} workspace" if step else f"workspace {number}"
        self._carry_out(command.kind, f"Going to {where}", lambda: self._windows.go_to_workspace(number, step))

    def _carry_out(self, kind: str, reply: str, do) -> None:
        """`do` asks the window extension, and returns any problem."""
        problem = NO_EXTENSION
        if self._windows:
            try:
                problem = do()
            except WindowsUnavailable:
                pass
        if problem:
            self._report(f"{kind}: not done")
            self._feedback.say(problem)
        else:
            self._report(reply[0].lower() + reply[1:])
            self._feedback.opened(reply)

    def _remind(self, said: str) -> Outcome:
        found = self._actions.reminders.read(said)
        return self._actions.reminders.add(found) if isinstance(found, Reminder) else found

    def _system(self, command) -> None:
        if not self._allowed(SYSTEM_COMMANDS[command.kind]):
            return
        if command.kind == "note" and not command.name:
            self._report("taking a note")
            self._feedback.say("Go ahead")
            self._note_next = True
            return
        if command.kind == "note":
            self._add_note(command.name)
            return
        actions = self._actions
        outcome = {
            "volume": lambda: actions.volume(command.option, command.amount),
            "media": lambda: actions.media(command.option),
            "brightness": lambda: actions.brightness(command.option, command.amount),
            "dark_mode": lambda: actions.dark_mode(command.option == "on"),
            "quiet": lambda: actions.quiet(command.option == "on"),
            "wifi": lambda: actions.wifi(command.option == "on"),
            "bluetooth": lambda: actions.bluetooth(command.option == "on"),
            "screenshot": actions.screenshot,
            "lock": actions.lock,
            "time": actions.time,
            "date": actions.date,
            "battery": actions.battery,
            "disk": actions.disk,
            "memory": actions.memory,
            "computer": actions.computer,
            "timer": lambda: actions.timers.start(command.amount),
            "cancel_timer": actions.timers.cancel,
            "timer_left": actions.timers.left,
            "sum": lambda: Outcome(True, answer(command.said)),
            "reminder": lambda: self._remind(command.said),
            "reminders": lambda: actions.reminders.upcoming(),
            "cancel_reminders": lambda: (
                actions.reminders.cancel_all() if command.option == "all" else actions.reminders.cancel_last()
            ),
            "open_notes": lambda: actions.notes.open(),
        }[command.kind]()
        self._tell(command.kind, outcome)

    def _add_note(self, text: str) -> None:
        outcome = self._actions.notes.add(text)
        if outcome.ok:
            self._tell("note", outcome)
            return
        self._report("note: not done")
        # the words would be lost with the reply: the popup keeps them
        self._feedback.say(outcome.reply, popup=f"{NOTE_NOT_SAVED.reply}: {text}")

    def _tell(self, kind: str, outcome: Outcome) -> None:
        self._report(f"{kind}: {'done' if outcome.ok else 'not done'}")
        if outcome.ok and kind not in QUESTIONS:
            self._feedback.opened(outcome.reply)
        else:
            self._feedback.say(outcome.reply)

    def _finish(self) -> None:
        self._wake.reset()
        self._preroll.clear()
        self._audio = []
        self.state = "idle"
