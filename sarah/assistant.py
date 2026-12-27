"""The main loop: wait for the wake phrase, take the command, open the app."""

from typing import Literal

import numpy as np

from sarah.audio import FRAME, SAMPLE_RATE, RingBuffer
from sarah.intent import has_wake_name, is_settings_request, parse
from sarah.tasks import OPEN_APPS, is_on

PREROLL_S = 2.0


def _frames(seconds: float) -> int:
    return round(seconds * SAMPLE_RATE / FRAME)


class Assistant:
    """Fed one frame at a time. Never prints or logs what was heard."""

    def __init__(
        self, wake, is_speech, transcribe, find_app, launch, feedback, flush, config,
        report=lambda event: None, explain: bool = False, open_settings=lambda: False,
    ):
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
            app = self._find_app(command.name)
            if app is None:
                self._report("no matching app")
                self._feedback.say(f"I couldn't find {command.name}")
            elif self._launch(app):
                self._report(f"opening {app.name}")
                self._feedback.opened(f"Opening {app.name}")
            else:
                self._report(f"could not open {app.name}")
                self._feedback.say(f"I couldn't open {app.name}")
        else:
            self._report("not an open command")
            self._feedback.notify(f"Heard: {text}")
        self._flush()  # drop what the microphone picked up while replying
        self._finish()

    def _finish(self) -> None:
        self._wake.reset()
        self._preroll.clear()
        self._audio = []
        self.state = "idle"
