"""The real guess, by sound, with an Assistant of fakes: what SARAH does with words misheard in practice."""

import pytest

from sarah.apps import App, match_app
from sarah.assistant import ANSWER_S
from sarah.config import Config
from sarah.sounds import Guess, guess
from test_assistant import QUIET, TALK, WAKE, Fakes, Rig, Windows

APP_LIST = [
    App("remmina.desktop", "Remmina"), App("slack.desktop", "Slack"), App("firefox.desktop", "Firefox"),
    App("terminal.desktop", "Terminal"), App("chrome.desktop", "Google Chrome"), App("files.desktop", "Files"),
    App("calculator.desktop", "Calculator"), App("editor.desktop", "Text Editor"), App("calendar.desktop", "Calendar"),
    App("clocks.desktop", "Clocks"), App("weather.desktop", "Weather"), App("maps.desktop", "Maps"),
    App("code.desktop", "Visual Studio Code"), App("writer.desktop", "LibreOffice Writer"),
    App("vlc.desktop", "VLC media player"), App("thunderbird.desktop", "Thunderbird Mail"),
    App("spotify.desktop", "Spotify"), App("gimp.desktop", "GIMP"), App("inkscape.desktop", "Inkscape"),
    App("software.desktop", "Software"), App("disks.desktop", "Disks"), App("monitor.desktop", "System Monitor"),
    App("viewer.desktop", "Document Viewer"), App("contacts.desktop", "Contacts"), App("passwords.desktop", "Passwords"),
    App("photos.desktop", "Photos"), App("videos.desktop", "Videos"), App("camera.desktop", "Cheese"),
    App("mail.desktop", "Evolution"), App("calc.desktop", "Sheets Viewer"), App("games.desktop", "Chess"),
]
BY_NAME = {app.name: app for app in APP_LIST}
NICKNAMES = {"chrome": "chrome.desktop"}
WEBSITES = {"YouTube": "https://www.youtube.com", "Gmail": "https://mail.google.com"}
FOLDERS = ["Downloads", "Documents", "Pictures", "Music"]


def find(name, exact=False):
    return match_app(name, APP_LIST, NICKNAMES, 0.75, exact)


def names():
    """The names the guess is given: as sarah/__main__.py gives them."""
    return [app.name for app in APP_LIST] + list(NICKNAMES), list(WEBSITES), FOLDERS


def run(said):
    """Heard "Sarah" and then `said`, with the real guess; returns the rig, the fakes and the windows."""
    fakes, windows = Fakes(), Windows()
    rig = Rig(
        [f"Hey Sarah {said}"], find=find, config=Config(aliases=NICKNAMES, websites=WEBSITES),
        actions=fakes.actions, windows=windows, guess=lambda heard: guess(heard, *names()),
    ).feed(WAKE, *[TALK] * 5, *[QUIET] * 10)
    return rig, fakes, windows


def settle(rig):
    """What a press of Yes does, if the popup asked: the main loop carries it out."""
    if rig.yeses:
        rig.yeses[0]()
        rig.feed(QUIET)


def test_dark_mood_off_turns_dark_mode_off():
    rig, fakes, _ = run("dark mood off")
    settle(rig)
    assert fakes.calls == [("dark_mode", False)]


def test_put_slack_on_the_lift_tiles_slack_left():
    rig, fakes, windows = run("put slack on the lift")
    settle(rig)
    assert windows.calls == [("tile", BY_NAME["Slack"].id, "Slack", "left")]


def test_open_remnant_opens_remmina():
    rig, _, _ = run("open remnant")
    settle(rig)
    assert rig.launched == [BY_NAME["Remmina"]]


def test_turn_on_ofi_is_only_asked_about_and_yes_turns_wifi_on():
    rig, fakes, _ = run("turn on OFI")
    assert fakes.calls == [] and rig.yeses  # asked, not done
    settle(rig)
    assert fakes.calls == [("wifi", True)]


def test_volume_done_turns_the_volume_down():
    rig, fakes, _ = run("volume done")
    settle(rig)
    assert fakes.calls == [("volume", "down", None)]


@pytest.mark.parametrize("said", ["close fire folks", "load the screen"])
def test_nothing_is_closed_or_locked_by_a_guess(said):
    rig, fakes, windows = run(said)
    settle(rig)
    assert all(call[0] != "lock" for call in fakes.calls)
    assert windows.calls == [] and rig.launched == []  # no window is closed or moved


def test_turn_off_the_tv_does_nothing_by_itself():
    rig, fakes, windows = run("turn off the TV please")
    assert fakes.calls == [] and windows.calls == [] and rig.launched == []


@pytest.mark.parametrize("said", ["is coming to dinner tonight", "the meeting is at ten"])
def test_ordinary_talk_is_heard_and_nothing_more(said):
    rig, fakes, windows = run(said)
    assert rig.popups == [f"Heard: Hey Sarah {said}"] and rig.yeses == []
    assert fakes.calls == [] and windows.calls == [] and rig.launched == []


def test_a_nickname_beside_its_app_name_is_no_rival():
    """"chrome" is both a nickname and in the app's name: the same app, so the command is still sure."""
    apps = ["Google Chrome", "Files", "Terminal", "Firefox", "Slack", "chrome"]
    assert guess("minimize chrome", apps) == Guess("minimize chrome", True)


def test_a_nickname_that_is_misheard_is_asked_about_and_yes_minimizes_the_app():
    rig, _, windows = run("minimize crome")
    assert rig.yeses and windows.calls == []  # asked, not done
    settle(rig)
    assert windows.calls == [("minimize", BY_NAME["Google Chrome"].id, "Google Chrome", False)]
