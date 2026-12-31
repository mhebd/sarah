import time

import pytest

from sarah import sounds
from sarah.intent import parse
from sarah.sounds import Guess, guess

APPS = [
    "Firefox", "Chrome", "Terminal", "Files", "Settings", "Calculator", "Slack", "VLC", "Spotify",
    "LibreOffice Writer", "LibreOffice Calc", "Text Editor", "Discord", "GIMP", "OBS Studio", "Thunderbird",
    "Calendar", "Clocks", "Software", "Remmina",
]
WEBSITES = ["YouTube", "Gmail", "GitHub"]
FOLDERS = ["Downloads", "Documents", "Pictures"]
ALLOWED = {
    "open", "move", "maximize", "minimize", "restore", "shrink", "desktop", "switch", "tile", "workspace",
    "volume", "media", "brightness", "dark_mode", "quiet", "wifi", "bluetooth", "screenshot", "time", "date",
    "battery", "disk", "memory", "computer", "timer_left", "reminders", "open_notes",
}


def kind_of(text: str) -> str:
    return parse("Sarah " + text).kind


@pytest.mark.parametrize(
    "heard,said",
    [
        ("open Firefox", "open Firefox"),
        ("open Terminal", "open Terminal"),
        ("switch to Chrome", "switch to Chrome"),
        ("volume up", "volume up"),
        ("show desktop", "show desktop"),
        ("what time is it", "what time is it"),
    ],
)
def test_plain_command_is_sure(heard, said):
    assert guess(heard, APPS, WEBSITES, FOLDERS) == Guess(said, True)


@pytest.mark.parametrize(
    "heard,said,sure",
    [
        ("maximus Terminal", "maximize Terminal", True),
        ("dark mood off", "dark mode off", True),
        ("put slack on the lift", "put Slack on the left", True),
        ("open you tube", "open YouTube", True),
        ("volume dawn", "volume down", True),
        ("open remnant", "open Remmina", False),
        ("turn of wifi", "turn off Wi-Fi", False),
    ],
)
def test_misheard_command_is_guessed(heard, said, sure):
    assert guess(heard, APPS, WEBSITES, FOLDERS) == Guess(said, sure)


@pytest.mark.parametrize("heard", ["close Terminal", "clothes Terminal", "close all windows", "quit Chrome"])
def test_closing_is_never_guessed(heard):
    assert guess(heard, APPS, WEBSITES, FOLDERS) is None


@pytest.mark.parametrize(
    "heard",
    [
        "lock the screen", "mute", "unmute", "cancel the timer", "delete my reminders", "remind me at five",
        "timer for five minutes", "note buy milk", "stop", "remove Chrome", "exit",
    ],
)
def test_unsafe_words_are_never_guessed(heard):
    assert guess(heard, APPS, WEBSITES, FOLDERS) is None


@pytest.mark.parametrize("heard", ["turn of wifi", "turn off wi fi", "turn on Wi-Fi", "bluetooth off"])
def test_wifi_and_bluetooth_are_never_sure(heard):
    found = guess(heard, APPS, WEBSITES, FOLDERS)
    assert found is None or found.sure is False


def test_talk_gives_none():
    assert guess("is coming to dinner tonight", APPS, WEBSITES, FOLDERS) is None
    assert guess("I think we should move the meeting", APPS, WEBSITES, FOLDERS) is None


@pytest.mark.parametrize("heard", ["", "   ", "the", "a"])
def test_empty_text_gives_none(heard):
    assert guess(heard, APPS, WEBSITES, FOLDERS) is None


def test_no_apps_gives_none():
    assert guess("open terminal", []) is None


def test_app_names_with_signs_are_found():
    apps = ["Clocks & Timers", "Ubuntu Software (beta)", "Wi-Fi Settings"]
    found = guess("open Ubuntu Software beta", apps)
    assert found is not None and found.said == "open Ubuntu Software (beta)"
    assert kind_of(found.said) == "open"


def test_app_names_in_other_letters_are_left_out():
    apps = ["Калькулятор", "Terminal"]
    assert guess("open kalkulyator", apps) is None
    assert guess("open Terminal", apps) == Guess("open Terminal", True)


@pytest.mark.parametrize(
    "heard", ["close combat", "open close combat", "maximise close combat", "minimize lock screen"]
)
def test_apps_called_close_or_lock_never_close_or_lock(heard):
    apps = ["Close Combat", "Lock Screen", "Terminal"]
    found = guess(heard, apps)
    assert found is None or kind_of(found.said) in ALLOWED


def test_every_candidate_parses_to_an_allowed_kind():
    texts = [text for text, _, _ in sounds._options(sounds._FIXED, sounds._names(APPS, WEBSITES, FOLDERS))]
    assert len(texts) > 100
    for text in texts:
        assert kind_of(text) in ALLOWED, text


def test_candidates_never_set_a_number_or_mute():
    for text, _, _ in sounds._options(sounds._FIXED, sounds._names(APPS, WEBSITES, FOLDERS)):
        assert not any(char.isdigit() for char in text), text
        assert "mute" not in text and "close" not in text and "quit" not in text, text


def test_guesses_are_always_allowed_kinds():
    heards = [
        "maximus terminal", "minimise chrome", "remnant", "volume dawn", "brightness up please", "shut down",
        "dark mood off", "put slack on the lift", "open you tube", "open down loads folder", "wee fi off",
        "take a screen shot", "how much space is left", "pause music", "switch two calculator", "make text smaller",
    ]
    for heard in heards:
        found = guess(heard, APPS, WEBSITES, FOLDERS)
        if found is not None:
            assert kind_of(found.said) in ALLOWED, (heard, found)


def test_caches_are_bounded():
    for cached in (sounds._form, sounds._parsed):
        assert cached.cache_parameters()["maxsize"] == sounds.CACHE_SIZE


def test_repeated_calls_stay_quick_with_many_apps():
    apps = [f"Application {n} Name" for n in range(150)] + APPS
    started = time.perf_counter()
    for _ in range(5):
        guess("maximus terminal", apps, WEBSITES, FOLDERS)
    assert (time.perf_counter() - started) / 5 < 1.0
