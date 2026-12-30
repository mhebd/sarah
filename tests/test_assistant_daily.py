"""Websites, sums, notes, reminders and routines, from what was heard to what is done."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from sarah.apps import App
from sarah.config import Config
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
