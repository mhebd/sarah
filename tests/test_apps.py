from types import SimpleNamespace

import pytest

from sarah.apps import SETTINGS_APP, App, launch, match_app
from sarah.intent import parse

APPS = [
    App("com.anthropic.Claude.desktop", "Claude"),
    App("google-chrome.desktop", "Google Chrome"),
    App("code.desktop", "Visual Studio Code"),
    App("remmina.desktop", "Remote Desktop"),
    App("gnome-control-center.desktop", "Settings"),
    App("a.desktop", "Text Editor"),
    App("b.desktop", "Image Editor"),
]


def find(spoken, aliases=None):
    found = match_app(spoken, APPS, aliases or {}, 0.75)
    return found.id if found else None


def test_exact_and_case():
    assert find("CLAUDE") == "com.anthropic.Claude.desktop"


def test_filler_word_dropped():
    assert find("claude desktop") == "com.anthropic.Claude.desktop"


def test_full_name_wins():
    assert find("remote desktop") == "remmina.desktop"


def test_one_word_of_name():
    assert find("chrome") == "google-chrome.desktop"


def test_near_miss():
    assert find("setings") == "gnome-control-center.desktop"


def test_alias():
    assert find("vs code", {"vs code": "code.desktop"}) == "code.desktop"


def test_ambiguous_launches_nothing():
    assert find("editor") is None


def test_unknown():
    assert find("photoshop") is None


def test_alias_to_missing_app():
    assert find("web", {"web": "gone.desktop"}) is None


def test_launch_uses_argument_list():
    calls = []

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        return SimpleNamespace(returncode=0)

    assert launch(APPS[0], run=run) is True
    assert calls[0][0] == ["gtk-launch", "com.anthropic.Claude.desktop"]
    assert not calls[0][1].get("shell")


def test_launch_failure():
    assert launch(APPS[0], run=lambda argv, **kwargs: SimpleNamespace(returncode=1)) is False


def test_same_name_twice_opens_one():
    twins = [App("z-flatpak.desktop", "Firefox"), App("firefox.desktop", "Firefox")]
    assert match_app("firefox", twins, {}, 0.75).id == "firefox.desktop"


@pytest.mark.parametrize("spoken", ["file", "open files"])
def test_singular_or_plural_of_a_name(spoken):
    apps = [App("nautilus.desktop", "Files"), App("roller.desktop", "File Roller")]
    found = match_app(spoken.removeprefix("open "), apps, {}, 0.75)
    assert found.id == "nautilus.desktop"


def test_plural_said_for_a_singular_name():
    assert find("settings") == "gnome-control-center.desktop"
    assert match_app("calculators", [App("calc.desktop", "Calculator")], {}, 0.99).id == "calc.desktop"


def test_plain_settings_is_still_the_system_app():
    apps = [App("s.desktop", "Settings"), SETTINGS_APP]
    assert match_app("settings", apps, {}, 0.75).id == "s.desktop"


@pytest.mark.parametrize("nickname", ["the browser", "browser please", "my browser for me"])
def test_nickname_with_words_the_parser_drops_still_works(nickname):
    spoken = parse(f"Sarah open {nickname}").name
    assert match_app(spoken, APPS, {nickname: "google-chrome.desktop"}, 0.75).id == "google-chrome.desktop"


@pytest.mark.parametrize("said", ["terminal tab", "terminal 2", "but terminal", "not terminal", "terminol"])
def test_exact_matching_takes_no_near_misses(said):
    apps = [App("term.desktop", "Terminal"), App("chrome.desktop", "Google Chrome")]
    assert match_app(said, apps, {}, 0.6) is not None
    assert match_app(said, apps, {}, 0.6, exact=True) is None


@pytest.mark.parametrize("said", ["terminal", "chrome", "google chrome", "browser", "chrome app"])
def test_exact_matching_still_takes_part_of_a_name_and_nicknames(said):
    apps = [App("term.desktop", "Terminal"), App("chrome.desktop", "Google Chrome")]
    assert match_app(said, apps, {"browser": "chrome.desktop"}, 0.6, exact=True)
