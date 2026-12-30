"""Websites, sums, notes, reminders and routines, from what was heard to what is done."""

from dataclasses import replace

import pytest

from sarah.apps import App
from sarah.config import Config
from test_assistant import CLAUDE, Fakes, Windows, command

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
