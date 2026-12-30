import re
from typing import get_args

from sarah.examples import GROUPS
from sarah.intent import Parsed, parse

SAID = [say for _, rows in GROUPS for say, _ in rows]
# words quoted in an explanation that are not commands by themselves
NOT_COMMANDS = {"folder", "this window"}


def test_every_example_is_a_command():
    for said in SAID:
        assert said.startswith("Hey Sarah, ")
        assert parse(said).kind not in ("other", "only_wake"), said


def test_so_is_every_other_way_an_explanation_quotes():
    quoted = [words for _, rows in GROUPS for _, does in rows for words in re.findall("“(.+?)”", does)]
    assert quoted
    for words in set(quoted) - NOT_COMMANDS:
        said = f"Hey Sarah, {words}" if words.split()[0] not in ("launch", "start") else f"Hey Sarah, {words} Files"
        assert parse(said).kind not in ("other", "only_wake"), words


def test_every_kind_of_command_has_an_example():
    kinds = set(get_args(Parsed.__annotations__["kind"])) - {"other", "only_wake"}
    assert {parse(said).kind for said in SAID} == kinds


def test_every_option_has_an_example():
    found = {(p.kind, p.option) for p in map(parse, SAID)}
    for kind, options in {
        "volume": ("up", "down", "mute", "unmute", ""),
        "media": ("play", "pause", "next", "previous"),
        "brightness": ("up", "down", ""),
        "dark_mode": ("on", "off"),
        "quiet": ("on", "off"),
        "wifi": ("off",),
        "bluetooth": ("off",),
        "workspace": ("next", "previous", ""),
        "tile": ("left",),
        "cancel_reminders": ("all", "last"),
    }.items():
        for option in options:
            assert (kind, option) in found, (kind, option)


def test_no_example_is_listed_twice():
    assert len(SAID) == len(set(SAID)) == len({repr(parse(said)) for said in SAID})


def test_the_groups():
    assert [title for title, _ in GROUPS] == [
        "Apps and folders", "Windows", "Workspaces and displays", "Sound and media", "Screen and notifications",
        "Wi-Fi and Bluetooth",
        "Time, battery, timers, sums and computer status", "Notes and reminders",
    ]
    for _, rows in GROUPS:
        for said, does in rows:
            assert does and not does.endswith(".")


def explanation(said):
    return next(does for _, rows in GROUPS for example, does in rows if example == f"Hey Sarah, {said}")


def test_show_desktop_says_it_is_this_workspace():
    assert "windows on this workspace" in explanation("show desktop")


def test_dark_mode_promises_only_apps_that_follow_it():
    assert "apps that follow the system's dark style" in explanation("dark mode on")
