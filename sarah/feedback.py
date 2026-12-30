"""Popups and spoken replies."""

import subprocess

from sarah.replies import in_language

# for an ended timer, as the voice may be off; fixed arguments only
CHIME = ["canberra-gtk-play", "--id=alarm-clock-elapsed"]


class Feedback:
    def __init__(self, voice: bool, run=subprocess.run, speak=None, popup_on_open: bool = True, language: str = "en"):
        self._language = language
        self._popup_on_open = popup_on_open
        self._voice = voice
        self._speak = speak  # the natural voice; returns False if it cannot
        self._run = run

    def notify(self, message: str) -> None:
        self._call(["notify-send", "--app-name=SARAH", "--", "SARAH", in_language(self._language, message)])

    def say(self, message: str) -> None:
        self.notify(message)
        self._voiced(message)

    def opened(self, message: str) -> None:
        """Something is opening, as asked: the popup for this can be switched off."""
        if self._popup_on_open:
            self.notify(message)
        self._voiced(message)

    def chime(self) -> None:
        self._call(CHIME)

    def _voiced(self, message: str) -> None:
        message = in_language(self._language, message)
        if self._voice and not (self._speak and self._speak(message)):
            language = [] if self._language == "en" else ["--language", self._language]
            self._call(["spd-say", "--wait", *language, "--", message])

    def _call(self, argv: list[str]) -> None:
        try:
            self._run(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            pass  # a reply that cannot be given must not stop SARAH
