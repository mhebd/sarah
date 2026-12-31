"""A misheard command is guessed by sound: carried out when sure, asked about when not."""

import threading
from dataclasses import dataclass

import pytest

from sarah.apps import App
from sarah.assistant import ANSWER_S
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


def asked(answer=Guessed("open Claude", False), heard=("Hey Sarah open photoshop",), **options):
    """A rig in which a guess is asked about: the popup's "Yes" is in `yeses`, not yet pressed."""
    guesser = Guesser(answer)
    rig = Rig(list(heard), apps=options.pop("apps", APPS), guess=guesser, **options)
    rig.feed(WAKE, *[TALK] * 5, *[QUIET] * 10)
    return rig


def test_yes_is_carried_out_when_idle_and_pressed_from_another_thread():
    rig = asked()
    assert rig.launched == [] and rig.said == []
    thread = threading.Thread(target=rig.yeses[0], name="teach")
    thread.start()
    thread.join(5)
    assert rig.launched == []  # nothing is done in the popup's thread
    rig.feed(QUIET)
    assert rig.launched == [CLAUDE] and rig.said == ["Opening Claude"]
    assert rig.assistant.state == "idle" and rig.flushes == 2


def test_yes_waits_until_sarah_is_idle_again():
    rig = asked(heard=("Hey Sarah open photoshop", "mumble"))
    rig.feed(WAKE)  # capturing
    rig.yeses[0]()
    rig.feed(*[TALK] * 5, *[QUIET] * 10)  # no name in what was said: ignored, and SARAH is idle
    assert rig.launched == []
    rig.feed(QUIET)
    assert rig.launched == [CLAUDE]


def test_a_newer_command_cancels_the_question():
    rig = asked(heard=("Hey Sarah open photoshop", "Hey Sarah open Claude"))
    rig.feed(WAKE)
    rig.yeses[0]()
    rig.feed(*[TALK] * 5, *[QUIET] * 10)  # a newer command is taken, and carried out
    rig.feed(QUIET)
    assert rig.launched == [CLAUDE] and rig.said == ["Opening Claude"]


def test_a_question_is_good_for_sixty_seconds():
    now = [0.0]
    rig = asked(clock=lambda: now[0])
    now[0] = 60.0
    rig.yeses[0]()
    rig.feed(QUIET)
    assert rig.launched == [CLAUDE]


def test_a_question_older_than_sixty_seconds_does_nothing():
    now = [0.0]
    rig = asked(clock=lambda: now[0])
    now[0] = 60.5
    rig.yeses[0]()
    rig.feed(QUIET)
    assert rig.launched == [] and rig.said == []


def test_only_the_newest_question_counts():
    rig = asked(heard=("Hey Sarah open photoshop", "Hey Sarah open photoshop"))
    rig.feed(WAKE, *[TALK] * 5, *[QUIET] * 10)
    rig.yeses[0]()
    rig.feed(QUIET)
    assert rig.launched == []
    rig.yeses[1]()
    rig.feed(QUIET)
    assert rig.launched == [CLAUDE]


def test_yes_is_checked_again_when_pressed():
    config = Config()
    rig = asked(config=config)
    config.tasks["guess"] = False
    rig.yeses[0]()
    rig.feed(QUIET)
    assert rig.launched == []


def test_yes_is_checked_again_for_the_app_still_being_there():
    apps = dict(APPS)
    rig = asked(apps=apps)
    del apps["claude"]
    rig.yeses[0]()
    rig.feed(QUIET)
    assert rig.launched == [] and rig.said == []


def test_yes_pressed_without_a_question_does_nothing():
    rig = command(["Hey Sarah mix song"], apps=APPS)
    rig.feed(QUIET)
    assert rig.launched == []


def test_a_command_of_a_kind_that_is_never_guessed_is_not_guessed_about():
    rig, guesser = misheard("close Fierfox", Guessed("open Claude", True))
    assert guesser.asked == [] and rig.launched == [] and rig.said == ["I couldn't find fierfox"]


def test_talk_that_is_no_command_is_still_guessed_about():
    rig, guesser = misheard("go to bed", Guessed("open Claude", True))
    assert guesser.asked == ["go to bed"] and rig.launched == [CLAUDE]


def test_a_newer_command_takes_the_question_popup_away():
    rig = asked(heard=("Hey Sarah open photoshop", "Hey Sarah open Claude"))
    assert rig.dropped == 0
    rig.feed(WAKE, *[TALK] * 5, *[QUIET] * 10)  # a newer command, which is understood
    assert rig.dropped == 1 and rig.launched == [CLAUDE]


def test_yes_after_sixty_seconds_does_nothing_and_logs_no_words():
    now = [0.0]
    rig = asked(clock=lambda: now[0])
    now[0] = ANSWER_S + 0.5
    rig.yeses[0]()
    rig.feed(QUIET)
    assert rig.launched == [] and rig.said == []
    assert not any("photoshop" in event for event in rig.events)
