"""The main loop: wait for the wake phrase, take the command, carry it out."""

from typing import Literal

import numpy as np

from sarah.apps import SETTINGS_APP
from sarah.audio import FRAME, SAMPLE_RATE, RingBuffer
from sarah.intent import THIS_WINDOW, has_wake_name, is_settings_request, parse
from sarah.tasks import CLOSE_APPS, MOVE_WINDOWS, OPEN_APPS, WINDOW_SIZE, is_on
from sarah.windows import WindowsUnavailable

PREROLL_S = 2.0
# also what happens on the lock screen, where GNOME switches extensions off
NO_EXTENSION = "I can't control windows right now. If the screen is not locked, run SARAH's install-service again, then log out and in"
WINDOW_REPLIES = {"close": "Closing", "minimize": "Minimizing", "maximize": "Maximizing", "restore": "Restoring"}


def _frames(seconds: float) -> int:
    return round(seconds * SAMPLE_RATE / FRAME)


class Assistant:
    """Fed one frame at a time. Never prints or logs what was heard."""

    def __init__(
        self, wake, is_speech, transcribe, find_app, launch, feedback, flush, config,
        report=lambda event: None, explain: bool = False, open_settings=lambda: False, windows=None,
    ):
        self._windows = windows
        self._wake = wake
        self._config = config
        self._open_settings = open_settings
        self._is_speech = is_speech
        self._transcribe = transcribe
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
        self.state: Literal["idle", "capturing"] = "idle"

    def feed(self, frame: np.ndarray) -> None:
        speaking = self._is_speech(frame)
        if self.state == "idle":
            self._preroll.add(frame)
            phrase = self._wake.process(frame, speaking)
            if phrase:
                self._report(f"woke: {phrase}")
                self.state = "capturing"
                self._audio = [self._preroll.get()]
                self._elapsed = self._quiet = 0
                self._fresh = True  # speech not yet transcribed
            return

        self._audio.append(frame)
        self._elapsed += 1
        if speaking:
            self._quiet, self._fresh = 0, True
        else:
            self._quiet += 1
        too_long = self._elapsed >= self._longest
        if self._fresh and (self._quiet >= self._silence or too_long):
            self._act()
        elif too_long or (not self._fresh and self._elapsed >= self._timeout):
            self._report("no command followed")
            self._finish()

    def _act(self) -> None:
        text = self._transcribe(np.concatenate(self._audio))
        if not has_wake_name(text):
            self._report("ignored: the words did not include 'Sarah'")
            if self._explain:
                self._feedback.notify(f"Ignored, no 'Sarah' heard: {text}")
            self._finish()
            return

        command = parse(text)
        if command.kind == "only_wake":
            if self._elapsed < self._timeout:
                self._fresh = False  # wait for more speech
                return
            self._report("no command followed")
            self._finish()
            return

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
            self._open(command)
        elif command.kind == "move":
            self._move(command)
        elif command.kind in WINDOW_REPLIES:
            self._change(command)
        else:
            self._report("not a command")
            self._feedback.notify(f"Heard: {text}")
        self._flush()  # drop what the microphone picked up while replying
        self._finish()

    def _find(self, name: str, exact: bool = False):
        app = self._find_app(name, exact)
        if app is None:
            self._report("no matching app")
            self._feedback.say(f"I couldn't find {name}")
        return app

    def _open(self, command) -> None:
        app = self._find(command.name)
        if app is None:
            return
        placing = bool(command.workspace or command.display)
        allowed = placing and is_on(self._config, MOVE_WINDOWS)
        before = None
        if allowed and self._windows:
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
            return
        if not allowed:
            self._feedback.say(MOVE_WINDOWS.off_reply)
            return
        problem = NO_EXTENSION
        if before is not None:
            try:
                problem = self._windows.place_new(app.id, app.name, before, command.workspace, command.display)
            except WindowsUnavailable:
                pass
        if problem:
            self._report("could not place the window")
            self._feedback.say(problem)

    def _move(self, command) -> None:
        self._on_windows(
            command, MOVE_WINDOWS, "Moving",
            lambda app_id, name: self._windows.move(app_id, name, command.workspace, command.display),
        )

    def _change(self, command) -> None:
        self._on_windows(
            command, CLOSE_APPS if command.kind == "close" else WINDOW_SIZE, WINDOW_REPLIES[command.kind],
            lambda app_id, name: self._windows.act(command.kind, app_id, name, command.every),
        )

    def _on_windows(self, command, task, reply: str, do) -> None:
        """`do` gets the app's ID (None for the window in use) and name, and returns any problem."""
        if not is_on(self._config, task):
            self._report(f"{task.key} is off")
            self._feedback.say(task.off_reply)
            return
        app_id, name = None, "this window"
        if command.name not in THIS_WINDOW:
            app = SETTINGS_APP if is_settings_request(command.name) else self._find(
                command.name, exact=command.kind == "close"  # "close the Terminal tab" must not close Terminal
            )
            if app is None:
                return
            app_id, name = app.id, app.name
        problem = NO_EXTENSION
        if self._windows:
            try:
                problem = do(app_id, name)
            except WindowsUnavailable:
                pass
        if problem:
            self._report(f"{command.kind}: not done")
            self._feedback.say(problem)
        else:
            self._report(f"{reply.lower()} {name}")
            self._feedback.opened(f"{reply} {name}")

    def _finish(self) -> None:
        self._wake.reset()
        self._preroll.clear()
        self._audio = []
        self.state = "idle"
