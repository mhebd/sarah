"""Popups and spoken replies."""

import subprocess
from collections.abc import Callable

from sarah.replies import in_language

# for an ended timer, as the voice may be off; fixed arguments only
CHIME = ["canberra-gtk-play", "--id=alarm-clock-elapsed"]
OWN_POPUPS = 5  # more reminders than this at once share one popup
SPOKEN = 4  # and more than this are not all read out


class Gathered:
    """Stands in for `Feedback` while a routine runs.

    What worked is not mentioned. What has to be heard, a problem or the answer to a question,
    is kept for the end, each once.
    """

    def __init__(self):
        self.said: dict[str, str | None] = {}  # each message, and its popup where that differs

    def say(self, message: str, popup: str | None = None) -> None:
        self.said.setdefault(message, popup)

    def opened(self, message: str) -> None:
        pass


class Feedback:
    def __init__(
        self, voice: bool, run=subprocess.run, speak=None, popup_on_open: bool = True, language: str = "en",
        teach_button=None,
    ):
        self._teach_button = teach_button
        self._language = language
        self._popup_on_open = popup_on_open
        self._voice = voice
        self._speak = speak  # the natural voice; returns False if it cannot
        self._run = run

    def notify(self, message: str, teach: str | None = None, yes: Callable[[], None] | None = None) -> None:
        """A popup. With `teach`, what was heard, it gets a button to make a correction of it.

        With `yes` as well, a "Yes" button that calls it, for a question about what was heard.
        """
        start = ["notify-send", "--app-name=SARAH"]
        text = ["--", "SARAH", in_language(self._language, message)]
        if teach is None or self._teach_button is None:
            self._call([*start, *text])
            return
        actions = [f"--action=teach={in_language(self._language, 'Teach')}"]
        if yes is not None:
            actions.insert(0, f"--action=yes={in_language(self._language, 'Yes')}")
        self._teach_button.show(
            [*start, *actions, *text], teach, lambda: self._call([*start, *text]), yes=yes,
        )

    def close(self) -> None:
        if self._teach_button is not None:
            self._teach_button.close()

    def drop_question(self) -> None:
        """Take away a popup with a Yes button, if one waits: its question is out of date."""
        if self._teach_button is not None:
            self._teach_button.close_question()

    def say(self, message: str, popup: str | None = None) -> None:
        """Say `message` and show it, or show `popup` where there is more to keep than to say."""
        self.notify(popup or message)
        self._voiced(message)

    def opened(self, message: str) -> None:
        """Something is opening, as asked: the popup for this can be switched off."""
        if self._popup_on_open:
            self.notify(message)
        self._voiced(message)

    def remind(self, messages: list[str]) -> None:
        """Reminders that are due: popups that stay until closed, shown whether or not the voice is on."""
        shown = [in_language(self._language, message) for message in messages]
        for body in shown if len(shown) <= OWN_POPUPS else ["\n".join(shown)]:
            self._call(["notify-send", "--app-name=SARAH", "--urgency=critical", "--", "SARAH", body])
        if len(messages) > SPOKEN:  # reading them all out would keep SARAH busy for minutes
            left = len(messages) - (SPOKEN - 1)
            messages = [*messages[: SPOKEN - 1], f"{left} more reminders are on the screen"]
        for message in messages:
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
