"""A misheard command is guessed by sound: carried out when sure, asked about when not."""

from dataclasses import dataclass

import pytest

from sarah.apps import App
from sarah.config import Config
from test_assistant import CLAUDE, QUIET, TALK, WAKE, Fakes, Rig, Windows, command

TERMINAL = App("org.gnome.Terminal.desktop", "Terminal")
APPS = {"claude": CLAUDE, "terminal": TERMINAL}


@dataclass(frozen=True)
class Guessed:
    """What sarah.sounds gives: the command as text, and whether to carry it out at once."""

    said: str
    sure: bool


class Guesser:
    """Stands in for sarah.sounds.guess: records what it was asked, and answers `answer`."""

    def __init__(self, answer=None):
        self.answer, self.asked = answer, []

    def __call__(self, heard):
        self.asked.append(heard)
        return self.answer


def misheard(said="open photoshop", answer=None, **options):
    """Heard "Sarah" and then `said`, which is not a command SARAH knows."""
    guesser = Guesser(answer)
    rig = command([f"Hey Sarah {said}"], apps=options.pop("apps", APPS), guess=guesser, **options)
    return rig, guesser


def test_a_sure_guess_is_carried_out_as_usual():
    rig, guesser = misheard(answer=Guessed("open Claude", True))
    assert guesser.asked == ["open photoshop"]  # what comes after the name, as corrections see it
    assert rig.launched == [CLAUDE] and rig.said == ["Opening Claude"]
    assert "guessing a misheard command" in rig.events and rig.popups == []


def test_an_unsure_guess_is_asked_about_and_not_done():
    rig, _ = misheard(answer=Guessed("open Claude", False))
    assert rig.launched == [] and rig.said == []  # no voice for a question
    assert rig.popups == ["Did you mean: open Claude?"]
    assert rig.teachable == ["Hey Sarah open photoshop"]  # Teach gets what was heard, as now
    assert "asking about a guess" in rig.events and "Hey Sarah" not in " ".join(rig.events)


def test_a_guess_is_never_taken_when_the_switch_is_off():
    rig, guesser = misheard(answer=Guessed("open Claude", True), config=Config(tasks={"guess": False}))
    assert guesser.asked == [] and rig.launched == [] and rig.said == ["I couldn't find photoshop"]


def test_without_a_guesser_nothing_changes():
    rig = command(["Hey Sarah open photoshop"], apps=APPS)
    assert rig.said == ["I couldn't find photoshop"] and rig.popups == []


def test_a_guess_of_none_of_sarahs_leaves_the_heard_popup():
    rig, guesser = misheard("mix song", Guessed("open Claude", True))
    assert guesser.asked == ["mix song"] and rig.launched == [CLAUDE]
    rig, _ = misheard("mix song", None)
    assert rig.popups == ["Heard: Hey Sarah mix song"] and rig.teachable == ["Hey Sarah mix song"]


def test_a_guess_naming_nothing_sarah_can_find_is_not_taken():
    rig, _ = misheard(answer=Guessed("open Photoshop Pro", True))
    assert rig.launched == [] and rig.said == ["I couldn't find photoshop"]


def test_a_guess_that_names_no_app_is_not_taken_at_all():
    rig, _ = misheard("mix song", Guessed("maximize Gimp", True))
    assert rig.popups == ["Heard: Hey Sarah mix song"] and rig.said == []


def test_a_sure_guess_of_an_app_that_is_not_found_is_not_guessed_again():
    rig, guesser = misheard(answer=Guessed("open photoshop", True))
    assert guesser.asked == ["open photoshop"] and rig.said == ["I couldn't find photoshop"]


@pytest.mark.parametrize("said", [
    "close Claude", "quit Claude", "lock", "mute", "unmute", "volume 50", "brightness 50", "timer 5 minutes",
    "cancel timer", "note buy milk", "2 plus 2", "cancel reminders",
])
def test_what_is_never_guessed_is_never_done_or_asked(said):
    fakes, windows = Fakes(), Windows()
    rig, _ = misheard("mix song", Guessed(said, True), actions=fakes.actions, windows=windows)
    assert fakes.calls == [] and rig.launched == [] and windows.calls == []
    assert rig.popups == ["Heard: Hey Sarah mix song"] and rig.said == []


@pytest.mark.parametrize("said", ["turn on Wi-Fi", "turn off Bluetooth"])
def test_wifi_and_bluetooth_are_only_asked_about(said):
    fakes = Fakes()
    rig, _ = misheard("mix song", Guessed(said, True), actions=fakes.actions)
    assert fakes.calls == [] and rig.popups == [f"Did you mean: {said}?"]


@pytest.mark.parametrize("said, call", [
    ("volume up", ("volume", "up", None)),
    ("dark mode on", ("dark_mode", True)),
    ("what time is it", ("time",)),
])
def test_system_commands_are_guessed(said, call):
    fakes = Fakes()
    rig, _ = misheard("mix song", Guessed(said, True), actions=fakes.actions)
    assert fakes.calls == [call]


def test_a_guess_whose_switch_is_off_is_not_done():
    rig, _ = misheard(
        "mix song", Guessed("open Claude", True), config=Config(tasks={"open_apps": False}),
    )
    assert rig.launched == [] and rig.popups == ["Heard: Hey Sarah mix song"]


def test_a_window_guess_is_carried_out_on_a_window_that_is_found():
    windows = Windows()
    rig, _ = misheard("mix song", Guessed("maximize Terminal", True), windows=windows, actions=Fakes().actions)
    assert windows.calls == [("maximize", TERMINAL.id, "Terminal", False)]
    assert rig.said == ["Maximizing Terminal"]


def test_a_missing_folder_is_still_guessed_about_but_a_folder_that_exists_is_opened_as_before():
    fakes = Fakes(folders=())
    rig, guesser = misheard("open Downloads folder", Guessed("open Claude", True), actions=fakes.actions)
    assert guesser.asked == ["open downloads folder"] and rig.launched == [CLAUDE]
    assert fakes.calls == []


def test_this_window_and_settings_are_never_guessed_about():
    rig, guesser = misheard("maximize this window", Guessed("open Claude", True), windows=Windows())
    assert guesser.asked == [] and rig.launched == []
