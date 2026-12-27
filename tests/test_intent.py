import pytest

from sarah.intent import Parsed, has_wake_name, parse, is_settings_request


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Hey Sarah, open Claude desktop.", Parsed("open", "claude desktop")),
        ("Sara launch the Google Chrome please", Parsed("open", "google chrome")),
        ("so anyway. Hey Sarah start settings", Parsed("open", "settings")),
        ("Sarah, can you open Claude for me?", Parsed("open", "claude")),
        ("open files", Parsed("open", "files")),
        ("Hey Sarah.", Parsed("only_wake")),
        ("", Parsed("only_wake")),
        ("Sarah open", Parsed("other")),
        ("Sarah what time is it", Parsed("other")),
        ("Sarah don't open Claude", Parsed("other")),
    ],
)
def test_parse(text, expected):
    assert parse(text) == expected


@pytest.mark.parametrize(
    "text,named",
    [("Hey Sarah, open files", True), ("so Sara. open files", True), ("open files", False), ("the sahara", False), ("", False)],
)
def test_has_wake_name(text, named):
    assert has_wake_name(text) is named


@pytest.mark.parametrize(
    "text,name",
    [
        ("Sarah, open SARAH Settings", "sarah settings"),
        ("Hey Sarah, please open Sarah's settings.", "sarah's settings"),
        ("Hey Sarah, open Sarah’s Settings", "sarah's settings"),
        ("Sara. Hey Sarah open Claude", "claude"),
    ],
)
def test_parse_starts_at_the_last_name_followed_by_a_command(text, name):
    assert parse(text) == Parsed("open", name)


@pytest.mark.parametrize("text", ["Hey Sarah", "open claude Sarah"])
def test_a_trailing_name_is_still_only_a_wake(text):
    assert parse(text).kind == "only_wake"


@pytest.mark.parametrize("name", ["sarah settings", "sara's setting", "serah settings"])
def test_recognises_a_request_for_its_own_settings(name):
    assert is_settings_request(name)


@pytest.mark.parametrize("name", ["settings", "sarah", "sarah connor", "my sarah settings"])
def test_other_names_are_not_its_settings(name):
    assert not is_settings_request(name)
