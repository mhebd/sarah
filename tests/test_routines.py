import pytest

from sarah import routines as rules
from sarah.apps import SETTINGS_APP, App, match_app
from sarah.intent import Parsed, Refused
from sarah.routines import BadStep, check_routine, correction_to_routine, find_routine, load_routine

APPS = [App("google-chrome.desktop", "Google Chrome"), App("terminal.desktop", "Terminal"), SETTINGS_APP]
SITES = {"YouTube": "https://www.youtube.com"}
WORK = ["open Chrome on first workspace", "open Terminal on second workspace", "volume 30"]


def find_app(name, exact=False):
    return match_app(name, APPS, {}, 0.75, exact)


def no_apps(name, exact=False):
    raise AssertionError("the apps were not needed")


def save(said="start work", lines=None, saved=None, **options):
    return check_routine(said, WORK if lines is None else lines, saved or {}, find_app, SITES, **options)


def test_a_routine_is_saved_under_the_phrase_as_it_is_heard():
    assert save("Hey Sarah, Start Work please.") == ("start work", WORK)


def test_blank_lines_and_spaces_around_a_command_are_dropped():
    lines = ["", "  volume 30 ", "   ", "Sarah, mute"]
    assert save(lines=lines) == ("start work", ["volume 30", "Sarah, mute"])


@pytest.mark.parametrize(
    "said", ["start work", "go to work", "good night", "movie time", "open sesame", "close shop",
             "switch to study", "maximum focus", "quit it"],
)
def test_a_phrase_that_does_nothing_yet_may_be_used(said):
    assert save(said)[0] == said


@pytest.mark.parametrize(
    "said",
    ["mute", "lock the screen", "volume 30", "what time is it", "take a screenshot", "open chrome",
     "open Terminal please", "open settings", "close chrome", "go to chrome", "switch to terminal",
     "open youtube", "open youtube website", "open downloads folder", "open my music",
     "move this window to second workspace", "open chrome on second workspace", "go to next workspace"],
)
def test_a_phrase_that_already_does_something_is_refused(said):
    with pytest.raises(Refused, match="already does something"):
        save(said)


@pytest.mark.parametrize(
    "said, reason",
    [
        ("", "Type what you will say"),
        ("Hey Sarah", "Type what you will say"),
        ("please", "Type what you will say"),
        ("goodbye Sarah", "Leave “Sarah” out"),
        ("open Sarah Settings", "Leave “Sarah” out"),
        ("কাজ শুরু", "English"),
        ("work " * 30, "too long"),
    ],
)
def test_other_phrases_that_are_refused(said, reason):
    with pytest.raises(Refused, match=reason) as refused:
        save(said)
    assert not isinstance(refused.value, BadStep)


@pytest.mark.parametrize(
    "step",
    ["close Chrome", "close all Terminal windows", "lock the screen", "what time is it", "set a 5 minute timer",
     "open youtube", "open the YouTube website", "open downloads folder", "open my music", "show desktop",
     "go to second workspace", "close this window", "move Terminal to third workspace", "switch to chrome",
     "put chrome on the left", "open Terminl", "Hey Sarah, next song"],
)
def test_any_command_may_be_a_step(step):
    assert save(lines=[step]) == ("start work", [step])


@pytest.mark.parametrize(
    "step, reason",
    [
        ("sing a song", "not a command"),
        ("go to bed", "not a command"),
        ("open Foo", "no app, folder or website called “foo”"),
        ("close Foo", "no app called “foo”"),
        ("close Terminl", "no app called “terminl”"),  # no guessing at what to close
        ("open youtube on second workspace", "called “youtube”"),
        ("open nope website", "website called"),
        ("open Sarah Settings", "SARAH Settings"),
        ("open sarah", "SARAH Settings"),
        ("Hey Sarah, open settings", "SARAH Settings"),
        ("close Sarah settings", "SARAH Settings"),
        ("start work", "another routine"),  # itself
        ("good night", "another routine"),
        ("volume " + "3" * 200, "too long"),
    ],
)
def test_a_wrong_step_is_named(step, reason):
    with pytest.raises(BadStep, match=reason) as refused:
        save(lines=["mute", "", step, "pause"], saved={"good night": ["mute"]})
    assert refused.value.line == 3
    assert str(refused.value).startswith("Line 3")


@pytest.mark.parametrize(
    "opened", ["open YouTube", "open youtube website", "open Downloads", "open my documents folder"]
)
@pytest.mark.parametrize(
    "step",
    ["close this window", "minimize this window", "maximize it", "move to second workspace", "put it on the left",
     "make this window smaller"],
)
def test_the_window_in_use_is_not_acted_on_after_a_page_or_folder(opened, step):
    """SARAH cannot tell their window, so it would be whatever was in use before."""
    with pytest.raises(BadStep, match="say which app") as refused:
        save(lines=[opened, "mute", step])
    assert refused.value.line == 3

    routine = load_routine("start work", [opened, "mute", step, "pause"], {}, find_app, SITES)
    assert [kept.said for kept in routine.steps] == [opened, "mute", "pause"]
    assert [said for said, _ in routine.skipped] == [step]


@pytest.mark.parametrize(
    "lines",
    [
        ["close this window", "open YouTube"],
        ["open YouTube", "open Chrome", "maximize this window"],
        ["open YouTube", "switch to terminal", "close this window"],
        ["open YouTube", "go to chrome", "put it on the left"],
        ["open YouTube", "maximize chrome"],
        ["open Terminal", "close this window"],
        ["open Chrome on second workspace", "maximize this window"],
    ],
)
def test_the_window_in_use_may_be_acted_on_once_an_app_is_named(lines):
    assert save(lines=lines)[1] == lines


def test_a_hand_made_routine_that_does_something_does_not_take_the_command_away():
    assert save(lines=["mute"], saved={"mute": ["pause"]}) == ("start work", ["mute"])


def test_a_note_needs_its_text(monkeypatch):
    """The parser learns notes elsewhere: a note with no name is one that waits for its text."""
    said = {"sarah take a note": Parsed("note"), "sarah take a note buy milk": Parsed("note", "buy milk")}
    real = rules.parse
    monkeypatch.setattr(rules, "parse", lambda text: said.get(text) or real(text))
    with pytest.raises(BadStep, match="text of the note"):
        save(lines=["take a note"])
    assert save(lines=["take a note buy milk"])[1] == ["take a note buy milk"]


@pytest.mark.parametrize(
    "lines, reason",
    [([], "at least one command"), (["", "  "], "at least one command"), (["mute"] * 11, "at most 10")],
)
def test_one_to_ten_steps(lines, reason):
    with pytest.raises(Refused, match=reason):
        save(lines=lines)


def test_ten_steps_are_fine():
    assert len(save(lines=["mute"] * 10)[1]) == 10


def test_a_phrase_already_used_is_refused_unless_that_routine_is_being_edited():
    saved = {"Start work.": ["mute"], "good night": ["mute"]}
    with pytest.raises(Refused, match="already a routine"):
        save(saved=saved)
    assert save(saved=saved, replaces="Start work.")[0] == "start work"
    with pytest.raises(Refused, match="already a routine"):
        save("good night", saved=saved, replaces="Start work.")


def test_a_heard_phrase_gives_the_routine_and_its_commands():
    routine = find_routine("Hey Sarah, start work, please.", {"start work": WORK}, find_app, SITES)

    assert routine.name == "start work"
    assert [step.said for step in routine.steps] == WORK
    assert [step.command for step in routine.steps] == [
        Parsed("open", "chrome", workspace=1), Parsed("open", "terminal", workspace=2),
        Parsed("volume", amount=30),
    ]
    assert routine.skipped == () and "close" not in routine.kinds


def test_steps_that_cannot_be_used_now_are_left_out_and_reported():
    saved = {"start work": ["open Gone", "", "volume 30", "sing", "good night"], "good night": ["mute"]}

    routine = find_routine("Sarah start work", saved, find_app, SITES)

    assert [step.said for step in routine.steps] == ["volume 30"]
    assert [step for step, _ in routine.skipped] == ["open Gone", "sing", "good night"]
    reasons = [why for _, why in routine.skipped]
    assert reasons[0] == "Line 1, “open Gone”: there is no app, folder or website called “gone”."
    assert reasons[1].startswith("Line 4, “sing”: ")
    assert "another routine" in reasons[2]


def test_a_routine_says_what_kinds_of_command_it_has():
    routine = find_routine("Sarah good night", {"good night": ["pause", "close chrome"]}, find_app, SITES)
    assert "close" in routine.kinds


@pytest.mark.parametrize(
    "heard, saved",
    [
        ("Sarah start work", {}),
        ("Sarah start working", {"start work": ["mute"]}),
        ("Sarah start work now", {"start work": ["mute"]}),
        ("Sarah mute", {"mute": ["pause"]}),  # written by hand: it already does something
        ("Sarah start work", {"start work": []}),
        ("Sarah start work", {"start work": ["", " "]}),
        ("Sarah start work", {"start work": ["mute"] * 11}),
        ("Sarah", {"": ["mute"], "please": ["mute"]}),
    ],
)
def test_no_routine(heard, saved):
    assert find_routine(heard, saved, find_app, SITES) is None


def test_of_two_hand_written_alike_the_first_that_can_be_used_counts():
    saved = {"Start work": [], "start work.": ["mute"], "START WORK": ["pause"]}
    assert [step.said for step in find_routine("Sarah start work", saved, find_app, SITES).steps] == ["mute"]


def test_the_apps_are_not_looked_at_for_other_speech():
    assert find_routine("Sarah open Chrome", {"start work": WORK}, no_apps, SITES) is None
    assert correction_to_routine("mix song", "next song", {"start work": WORK}, no_apps, SITES) is None


def test_a_routine_that_is_not_used_says_why():
    with pytest.raises(Refused, match="already does something"):
        load_routine("mute", ["pause"], {}, find_app, SITES)
    with pytest.raises(Refused, match="at most 10"):
        load_routine("start work", ["mute"] * 11, {}, find_app, SITES)


def test_a_correction_may_lead_to_a_routine():
    saved = {"start work": WORK}

    said, routine = correction_to_routine("Hey Sarah, mix work.", "Sarah, start work", saved, find_app, SITES)

    assert (said, routine.name, len(routine.steps)) == ("mix work", "start work", 3)


@pytest.mark.parametrize(
    "heard, understand, reason",
    [
        ("", "start work", "Type what SARAH hears"),
        ("mute", "start work", "already understands"),
        ("good night", "start work", "already understands"),  # a routine of its own
        ("mix work", "good night", "never close"),
        ("mix work", "fresh start", "never cancel reminders"),
        ("mix work", "tidy up", "never cancel reminders"),
    ],
)
def test_what_a_correction_may_not_do_with_a_routine(heard, understand, reason):
    saved = {
        "start work": WORK, "good night": ["close chrome"],
        "fresh start": ["mute", "cancel my reminders"], "tidy up": ["cancel the last reminder"],
    }
    with pytest.raises(Refused, match=reason):
        correction_to_routine(heard, understand, saved, find_app, SITES)


INSTALLED_LATER = APPS + [App("sesame.desktop", "Sesame")]


def find_later(name, exact=False):
    return match_app(name, INSTALLED_LATER, {}, 0.75, exact)


@pytest.mark.parametrize("phrase", ["open sesame", "open chrome", "open youtube", "close terminal"])
def test_a_phrase_keeps_working_when_an_app_has_that_name(phrase):
    """It is the user's own phrase; only saving a new one refuses it."""
    routine = find_routine(f"Sarah {phrase}", {phrase: ["pause"]}, find_later, SITES)
    assert [step.said for step in routine.steps] == ["pause"]
    assert load_routine(phrase, ["pause"], {}, find_later, SITES).skipped == ()


@pytest.mark.parametrize(
    "phrase",
    ["mute", "lock the screen", "volume 30", "show desktop", "close this window", "what time is it",
     "go to next workspace", "open my notes", "take a note", "remind me at 5 to eat", "what is 5 plus 5",
     "move this window to second workspace"],
)
def test_a_fixed_command_written_by_hand_is_still_a_command(phrase):
    assert find_routine(f"Sarah {phrase}", {phrase: ["pause"]}, find_later, SITES) is None
    with pytest.raises(Refused, match="already does something"):
        load_routine(phrase, ["pause"], {}, find_later, SITES)


def test_a_routine_whose_name_an_app_has_since_taken_can_still_be_edited():
    saved = {"open sesame": ["mute"]}
    assert check_routine("open sesame", ["pause"], saved, find_later, SITES, replaces="open sesame")[1] == ["pause"]
    for replaces in (None, "good night"):
        with pytest.raises(Refused, match="already does something"):
            check_routine("open sesame", ["pause"], {}, find_later, SITES, replaces=replaces)
