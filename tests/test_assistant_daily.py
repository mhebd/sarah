"""Websites, sums, notes, reminders and routines, from what was heard to what is done."""

import subprocess
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from sarah.apps import App
from sarah.audio import FRAME
from sarah.config import Config
from sarah.notes import Notes
from sarah.reminders import Reminders
from sarah.timers import Timers
from test_assistant import CLAUDE, QUIET, TALK, WAKE, Fakes, Rig, Windows, command

SECOND = 13  # frames, a little over a second

SITES = {"YouTube": "https://www.youtube.com", "Google": "https://www.google.com", "Downloads": "https://d.example",
         "My Site": "https://mine.example"}
CHROME = App("google-chrome.desktop", "Google Chrome")
YOUTUBE_APP = App("youtube.desktop", "YouTube")
APPS = {"claude": CLAUDE, "google": CHROME, "google chrome": CHROME}


class Daily(Fakes):
    """Also the browser: it records the address."""

    def __init__(self, browser=True, **options):
        super().__init__(**options)
        self.browser = browser
        self.actions = replace(self.actions, open_website=self._open_website)

    def _open_website(self, address):
        self.calls.append(("website", address))
        return self.browser


def run(said, apps=APPS, config=None, fakes=None, **options):
    fakes = fakes or Daily()
    rig = command([f"Sarah {said}"], apps=apps, config=config or Config(websites=SITES), actions=fakes.actions, **options)
    return rig, fakes


@pytest.mark.parametrize(
    "said, address, name",
    [
        ("open YouTube", "https://www.youtube.com", "YouTube"),
        ("open you tube", "https://www.youtube.com", "YouTube"),
        ("open my YouTube please", "https://www.youtube.com", "YouTube"),
        ("open youtube website", "https://www.youtube.com", "YouTube"),
        ("open the Google site", "https://www.google.com", "Google"),
        ("open my site", "https://mine.example", "My Site"),
        # an app that only matches loosely comes after a website of exactly that name
        ("open Google", "https://www.google.com", "Google"),
    ],
)
def test_opens_a_website(said, address, name):
    rig, fakes = run(said)

    assert fakes.calls == [("website", address)] and rig.launched == []
    assert rig.said == rig.opened == [f"Opening {name}"]
    assert "youtube" not in " ".join(rig.events).casefold()


@pytest.mark.parametrize("apps, aliases", [
    ({"youtube": YOUTUBE_APP}, {}),
    ({"youtube": CHROME}, {"youtube": CHROME.id}),  # a nickname is as good as the name
])
def test_an_app_called_exactly_that_comes_first(apps, aliases):
    rig, fakes = run("open YouTube", apps=apps, config=Config(websites=SITES, aliases=aliases))
    assert fakes.calls == [] and rig.launched == list(apps.values())


def test_with_website_after_it_the_app_is_not_meant():
    rig, fakes = run("open YouTube website", apps={"youtube": YOUTUBE_APP})
    assert fakes.calls == [("website", "https://www.youtube.com")] and rig.launched == []


def test_a_folder_comes_before_a_website():
    rig, fakes = run("open Downloads")
    assert fakes.calls == [("open_folder", "Downloads")]


def test_a_website_that_is_not_there():
    rig, fakes = run("open nope website")
    assert rig.said == ["I couldn't find nope website"] and fakes.calls == [] and rig.launched == []


def test_a_website_that_does_not_open():
    rig, fakes = run("open YouTube", fakes=Daily(browser=False))
    assert rig.said == ["I couldn't open YouTube"] and rig.opened == []


def test_websites_belong_to_open_apps():
    rig, fakes = run("open YouTube", config=Config(websites=SITES, tasks={"open_apps": False}))
    assert rig.said == ["Opening apps is turned off"] and fakes.calls == []


@pytest.mark.parametrize("said", ["open YouTube on second workspace", "open youtube on secondary display"])
def test_a_website_is_not_placed(said):
    rig, fakes = run(said, windows=Windows())
    assert rig.said == ["I couldn't find youtube"] and fakes.calls == []


@pytest.mark.parametrize(
    "said, reply",
    [
        ("what is 15 percent of 2,400?", "15 percent of 2400 is 360"),
        ("what's 2.5 times 4", "2.5 times 4 is 10"),
        ("5 divided by 0", "You can't divide by zero"),
    ],
)
def test_a_sum_is_said(said, reply):
    rig, fakes = run(said)
    assert rig.said == [reply] and rig.opened == [] and fakes.calls == []  # an answer's popup is always shown
    assert "2400" not in " ".join(rig.events)


def test_sums_have_the_switch_of_time_and_timers():
    rig, _ = run("2 plus 2", config=Config(tasks={"answers": False}))
    assert rig.said == ["Time, battery, timers and sums is turned off"]


NOW = datetime(2026, 12, 30, 10, 0)


@pytest.fixture
def clock():
    return [NOW]


@pytest.fixture
def daily(tmp_path, clock):
    fakes = Daily()
    fakes.actions = replace(fakes.actions, reminders=Reminders(tmp_path / "reminders.json", lambda: clock[0]))
    return fakes


def test_a_reminder_is_set_and_said_back(daily):
    rig, _ = run("remind me at 5 PM to call Rahim.", fakes=daily)

    assert rig.said == rig.opened == ["I'll remind you today at 5:00 PM: call Rahim"]
    assert "Rahim" not in " ".join(rig.events)


@pytest.mark.parametrize(
    "said, reply",
    [
        ("remind me to call Rahim", "When should I remind you? Say at 5 PM, or in 20 minutes"),
        ("remind me every day at 9 to stretch", "I can't repeat a reminder yet"),
        ("what are my reminders", "There are no reminders"),
        ("cancel my reminders", "There are no reminders"),
    ],
)
def test_what_is_wrong_with_a_reminder_is_said(daily, said, reply):
    rig, _ = run(said, fakes=daily)
    assert rig.said == [reply] and rig.opened == []


def test_reminders_are_listed_and_cancelled(daily):
    run("remind me at 5 PM to call Rahim", fakes=daily)
    run("remind me tomorrow at 9 AM to pay the rent", fakes=daily)

    listed, _ = run("what are my reminders", fakes=daily)
    assert listed.said == ["Your reminders: today at 5:00 PM: call Rahim; tomorrow at 9:00 AM: pay the rent"]
    assert listed.opened == []  # an answer's popup is always shown
    last, _ = run("cancel the last reminder", fakes=daily)
    assert last.said == ["Cancelled the reminder for tomorrow at 9:00 AM: pay the rent"]
    cancelled, _ = run("cancel my reminders", fakes=daily)
    assert cancelled.said == cancelled.opened == ["The reminder is cancelled"]


@pytest.mark.parametrize(
    "said", ["remind me in 5 minutes to eat", "what are my reminders", "cancel my reminders"]
)
def test_reminders_have_the_notes_switch(daily, said):
    rig, _ = run(said, fakes=daily, config=Config(tasks={"notes": False}))
    assert rig.said == ["Notes and reminders is turned off"]
    assert daily.actions.reminders.upcoming().reply == "There are no reminders"


def test_a_reminder_that_is_due_is_announced_once(daily, clock):
    run("remind me in 5 minutes to eat", fakes=daily)
    rig = Rig([], actions=daily.actions).feed(*[QUIET] * SECOND)
    assert rig.reminded == [] and rig.chimes == 0
    clock[0] += timedelta(minutes=5)

    rig.feed(*[QUIET] * SECOND * 3)

    assert rig.reminded == [["Reminder: eat"]] and rig.chimes == 1 and rig.flushes == 1
    assert rig.said == [] and rig.assistant.state == "idle"


def test_a_reminder_due_while_a_command_is_taken_waits(daily, clock):
    run("remind me in 1 minute to eat", fakes=daily)
    rig = Rig(["Sarah open Claude"], actions=daily.actions).feed(WAKE)
    clock[0] += timedelta(minutes=2)
    rig.feed(*[TALK] * SECOND * 2)
    assert rig.reminded == []
    rig.feed(*[QUIET] * 10, *[QUIET] * SECOND)
    assert rig.said == ["Opening Claude"] and rig.reminded == [["Reminder: eat"]]


def test_reminders_and_timers_that_end_together_share_one_sound(daily, clock, tmp_path):
    now = [1000.0]
    timers = Timers(tmp_path / "timers.json", lambda: now[0])
    timers.start(5)
    run("remind me in 1 minute to eat", fakes=daily)
    run("remind me in 2 minutes to sleep", fakes=daily)
    clock[0] += timedelta(minutes=30)
    now[0] += 10
    actions = replace(daily.actions, timers=timers)

    rig = Rig([], actions=actions, config=Config(tasks={"notes": False})).feed(*[QUIET] * SECOND)

    assert rig.chimes == 1 and rig.said == ["Your 5 second timer is done"]
    assert rig.reminded == [["Reminder for today at 10:01 AM: eat", "Reminder for today at 10:02 AM: sleep"]]


class Opener:
    """`gio open`, without opening anything."""

    def __init__(self):
        self.calls = []

    def __call__(self, argv, **options):
        self.calls.append(argv)
        return subprocess.CompletedProcess(argv, 0)


@pytest.fixture
def noting(tmp_path):
    fakes = Daily()
    notes = Notes(tmp_path, lambda: NOW, run=Opener(), home=tmp_path)
    fakes.actions = replace(fakes.actions, notes=notes)
    return fakes


def written(fakes):
    path = fakes.actions.notes.path
    return path.read_text() if path.exists() else ""


def test_a_note_said_in_one_go(noting):
    rig, _ = run("take a note buy Milk and eggs.", fakes=noting)

    assert written(noting) == "- 2026-12-30 10:00: buy Milk and eggs\n"
    assert rig.said == rig.opened == ["Noted: buy Milk and eggs"]
    assert "Milk" not in " ".join(rig.events)


def test_the_notes_are_opened(noting):
    run("take a note x", fakes=noting)
    rig, _ = run("open my notes", fakes=noting)
    assert rig.said == rig.opened == ["Opening your notes"] and rig.launched == []
    assert noting.actions.notes._run.calls == [["gio", "open", str(noting.actions.notes.path)]]


def test_without_notes_there_is_nothing_to_open(noting):
    rig, _ = run("open my notes", fakes=noting)
    assert rig.said == ["There are no notes yet"] and rig.opened == []


@pytest.mark.parametrize("said", ["take a note buy milk", "take a note", "open my notes"])
def test_notes_have_their_switch(noting, said):
    rig, _ = run(said, fakes=noting, config=Config(tasks={"notes": False}))
    assert rig.said == ["Notes and reminders is turned off"] and rig.assistant.state == "idle"
    assert written(noting) == ""


class Dictation:
    """SARAH just after "take a note", waiting for the note."""

    def __init__(self, noting, heard="Buy milk and eggs.", **options):
        self.noting, self.clips = noting, []

        def transcribe_note(audio):
            self.clips.append(len(audio) // FRAME)
            return heard

        self.rig = Rig(["Sarah, take a note."], actions=noting.actions, transcribe_note=transcribe_note, **options)
        self.rig.feed(WAKE, *[TALK] * 5, *[QUIET] * 10)

    def hear(self, *frames):
        self.rig.feed(*frames)
        return self


def test_a_note_in_two_steps(noting):
    d = Dictation(noting)
    assert d.rig.said == ["Go ahead"] and d.rig.assistant.state == "dictating" and d.rig.flushes == 1

    d.hear(*[QUIET] * 40, *[TALK] * 20, *[QUIET] * 24)  # a moment to think, then nearly 2 s of quiet
    assert d.rig.assistant.state == "dictating" and written(noting) == ""
    d.hear(QUIET)

    assert written(noting) == "- 2026-12-30 10:00: Buy milk and eggs\n"
    assert d.rig.said == ["Go ahead", "Noted: Buy milk and eggs"]
    assert d.rig.assistant.state == "idle" and d.rig.flushes == 2
    assert d.clips == [12 + 20 + 25]  # about a second of the quiet before it
    assert len(d.rig.heard) == 1  # the note is not transcribed as a command
    assert "milk" not in " ".join(d.rig.events)


def test_a_pause_shorter_than_two_seconds_keeps_the_note_going(noting):
    d = Dictation(noting).hear(*[TALK] * 10, *[QUIET] * 20, *[TALK] * 10, *[QUIET] * 20)
    assert d.rig.assistant.state == "dictating"


def test_sarahs_own_go_ahead_is_not_part_of_the_note(noting):
    d = Dictation(noting).hear(*[TALK] * 4, *[QUIET] * 96)
    assert d.clips == [] and d.rig.said == ["Go ahead", "I didn't hear a note"]


@pytest.mark.parametrize("sounds", [[QUIET] * 100, [QUIET] * 20 + [TALK] * 2 + [QUIET] * 78])
def test_nothing_said_within_eight_seconds(noting, sounds):
    d = Dictation(noting).hear(*sounds[:99])
    assert d.rig.assistant.state == "dictating"
    d.hear(sounds[99])
    assert d.rig.said == ["Go ahead", "I didn't hear a note"] and d.rig.assistant.state == "idle"
    assert written(noting) == "" and d.clips == []


def test_a_note_started_late_is_still_taken(noting):
    d = Dictation(noting).hear(*[QUIET] * 95, *[TALK] * 20, *[QUIET] * 25)
    assert d.rig.said[-1] == "Noted: Buy milk and eggs"


def test_a_note_ends_after_a_minute(noting):
    d = Dictation(noting).hear(*[TALK] * 749)
    assert d.rig.assistant.state == "dictating"
    d.hear(TALK)
    assert d.rig.assistant.state == "idle" and d.rig.said[-1] == "Noted: Buy milk and eggs"
    assert d.clips == [746]  # a minute of audio at most


@pytest.mark.parametrize("heard", ["Never mind.", "nevermind", "Cancel.", "Sarah, cancel.", "Hey Sarah, never mind please"])
def test_a_note_can_be_dropped(noting, heard):
    d = Dictation(noting, heard).hear(*[TALK] * 10, *[QUIET] * 25)
    assert d.rig.said == ["Go ahead", "OK, no note"] and written(noting) == ""


@pytest.mark.parametrize(
    "heard", ["cancel the gym membership", "never mind the bill, pay it", "tell Sarah cancel", "take a note"]
)
def test_only_the_whole_note_drops_it(noting, heard):
    d = Dictation(noting, heard).hear(*[TALK] * 10, *[QUIET] * 25)
    assert written(noting) == f"- 2026-12-30 10:00: {heard}\n"


@pytest.mark.parametrize("heard", ["", " . ", "..."])
def test_sounds_without_words_are_no_note(noting, heard):
    d = Dictation(noting, heard).hear(*[TALK] * 10, *[QUIET] * 25)
    assert d.rig.said == ["Go ahead", "I didn't hear a note"] and written(noting) == ""


def test_nothing_is_announced_while_a_note_is_taken(noting, tmp_path, clock):
    reminders = Reminders(tmp_path / "reminders.json", lambda: clock[0])
    noting.actions = replace(noting.actions, reminders=reminders)
    run("remind me in 1 minute to eat", fakes=noting)
    d = Dictation(noting)
    clock[0] += timedelta(minutes=5)
    d.hear(*[TALK] * 30)
    assert d.rig.reminded == []
    d.hear(*[QUIET] * 25, *[QUIET] * SECOND)
    assert d.rig.reminded == [["Reminder for today at 10:01 AM: eat"]]
