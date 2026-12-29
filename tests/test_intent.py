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


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Hey Sarah, open terminal on second workspace.", Parsed("open", "terminal", 2)),
        ("Hey Sarah, open terminal in the 3rd work space", Parsed("open", "terminal", 3)),
        ("Sarah open Chrome on secondary display", Parsed("open", "chrome", display="secondary")),
        ("Sarah open Chrome on the second screen please", Parsed("open", "chrome", display="secondary")),
        ("Sarah open files on the main monitor", Parsed("open", "files", display="primary")),
        ("Sarah open terminal on workspace three, primary display", Parsed("open", "terminal", 3, "primary")),
        ("Sarah open terminal on the second workspace of the secondary display", Parsed("open", "terminal", 2, "secondary")),
        ("Sarah move Chrome to second workspace", Parsed("move", "chrome", 2)),
        ("Sarah send the terminal to workspace to", Parsed("move", "terminal", 2)),
        ("Sarah put Claude desktop onto the external display", Parsed("move", "claude desktop", display="secondary")),
        ("Sarah move this window to primary display", Parsed("move", "this window", display="primary")),
        ("Sarah, move it to workspace 1 and second display", Parsed("move", "it", 1, "secondary")),
    ],
)
def test_parse_where_to_put_it(text, expected):
    assert parse(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Sarah open google workspace one", Parsed("open", "google workspace one")),
        ("Sarah open workspace one", Parsed("open", "workspace one")),
        ("Sarah open second screen", Parsed("open", "second screen")),
        ("Sarah open on screen keyboard", Parsed("open", "on screen keyboard")),
        ("Sarah open terminal in second window", Parsed("open", "terminal in second window")),
        ("Sarah move Chrome", Parsed("other")),
        ("Sarah move to second workspace", Parsed("other")),
    ],
)
def test_parse_keeps_names_that_only_look_like_places(text, expected):
    assert parse(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Sarah move the Chrome window to second workspace", Parsed("move", "chrome", 2)),
        ("Sarah move that window to my second display", Parsed("move", "that window", display="secondary")),
        ("Sarah move my window to display two", Parsed("move", "my window", display="secondary")),
        ("Sarah move this window to display number one", Parsed("move", "this window", display="primary")),
        ("Sarah move files to the 2nd monitor", Parsed("move", "files", display="secondary")),
        ("Sarah open terminal on my 1st screen", Parsed("open", "terminal", display="primary")),
        ("Sarah open terminal on my second workspace", Parsed("open", "terminal", 2)),
        ("Sarah open window manager", Parsed("open", "window manager")),
    ],
)
def test_parse_natural_ways_of_saying_where(text, expected):
    assert parse(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Hey Sarah, close Chrome.", Parsed("close", "chrome")),
        ("Sarah quit Chrome please", Parsed("close", "chrome")),
        ("Sarah close the Chrome window", Parsed("close", "chrome")),
        ("Sarah close Chrome windows", Parsed("close", "chrome")),  # without "all", one
        ("Sarah close this window", Parsed("close", "this window")),
        ("Sarah close Sarah Settings", Parsed("close", "sarah settings")),
        ("Sarah close all Chrome windows", Parsed("close", "chrome", every=True)),
        ("Sarah close all the windows of Chrome", Parsed("close", "chrome", every=True)),
        ("Sarah close all of the Chrome windows", Parsed("close", "chrome", every=True)),
        ("Sarah can you minimize terminal", Parsed("minimize", "terminal")),
        ("Sarah minimise this window", Parsed("minimize", "this window")),
        ("Sarah maximise the terminal", Parsed("maximize", "terminal")),
        ("Sarah maximize it", Parsed("maximize", "it")),
        ("Sarah close the app", Parsed("close", "app")),
        ("Sarah restore terminal", Parsed("restore", "terminal")),
    ],
)
def test_parse_window_actions(text, expected):
    assert parse(text) == expected


@pytest.mark.parametrize(
    "said",
    [
        "close", "minimize", "close all", "close all windows", "close all my windows", "close all these windows",
        "close all open windows", "close all apps", "quit it", "close all windows but Terminal",
        "close all windows except Google Chrome", "close everything but Terminal", "close not Terminal",
        "minimize all other windows", "minimize all windows but Terminal", "close Chrome on second workspace", "minimize this window on secondary display",
    ],
)
def test_an_unclear_window_action_is_not_a_command(said):
    assert parse(f"Sarah {said}") == Parsed("other")
