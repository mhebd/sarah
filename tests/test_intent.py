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
        ("Sarah move google workspace one", Parsed("other")),
        ("Sarah move Chrome second workspace", Parsed("other")),
        ("Sarah open first workspace", Parsed("open", "first workspace")),
        ("Sarah close first workspace", Parsed("close", "first workspace")),
        ("Sarah minimize first workspace", Parsed("minimize", "first workspace")),
        ("Sarah maximize the fast workspace", Parsed("maximize", "fast workspace")),
        ("Sarah open to first workspace", Parsed("other")),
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


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Sarah move to first workspace", Parsed("move", "this window", 1)),
        ("Sarah send to the second display", Parsed("move", "this window", display="secondary")),
        ("Sarah put on workspace three", Parsed("move", "this window", 3)),
        ("Sarah, can you move to the primary screen please", Parsed("move", "this window", display="primary")),
    ],
)
def test_parse_a_move_that_names_no_window_means_the_one_in_use(text, expected):
    assert parse(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Sarah move the first workspace", Parsed("move", "this window", 1)),
        ("Sarah move first workspace", Parsed("move", "this window", 1)),
        ("Sarah move the fast workspace", Parsed("move", "this window", 1)),
        ("Sarah send second display", Parsed("move", "this window", display="secondary")),
        ("Sarah put workspace three please", Parsed("move", "this window", 3)),
        ("Sarah move the second workspace and main screen", Parsed("move", "this window", 2, "primary")),
    ],
)
def test_parse_a_move_to_a_place_alone_needs_no_to(text, expected):
    assert parse(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Hey Sarah, maximus terminal.", Parsed("maximize", "terminal")),
        ("Hey Sarah, maximus down your are out", Parsed("maximize", "down your are out")),
        ("Sarah can you maximum this window", Parsed("maximize", "this window")),
        ("Sarah minimum Chrome", Parsed("minimize", "chrome")),
        ("Sarah restoring terminal", Parsed("restore", "terminal")),
        ("Sarah, maximus Sarah Settings", Parsed("maximize", "sarah settings")),
        ("Sarah maximus all windows but Terminal", Parsed("other")),
        ("Sarah minimum all windows", Parsed("other")),
    ],
)
def test_parse_a_half_heard_command_word(text, expected):
    assert parse(text) == expected


@pytest.mark.parametrize("said", ["clothes Chrome", "Claude's Chrome", "closer Chrome", "quite Chrome", "quiet Chrome"])
def test_closing_is_never_guessed(said):
    assert parse(f"Sarah {said}") == Parsed("other")


@pytest.mark.parametrize(
    "name",
    ["minimal timer", "fast notes", "maxima", "restore point", "portal 2", "portal 2 second screen", "portal 2 chicken workspace"],
)
def test_parse_repairs_no_word_of_an_app_name(name):
    assert parse(f"Sarah open {name}") == Parsed("open", name)


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Sarah move to fast workspace", Parsed("move", "this window", 1)),
        ("Sarah move Terminal 2 second workspace.", Parsed("move", "terminal", 2)),
        ("Sarah, move Terminal 2, second workspace.", Parsed("move", "terminal", 2)),
        ("Sarah move Terminal 2-shaken workspace.", Parsed("move", "terminal", 2)),
        ("Sarah move Terminal 2-shakened workspace.", Parsed("move", "terminal", 2)),
        ("Sarah move Chrome 2-3rd workspace.", Parsed("move", "chrome", 3)),
        ("Sarah move Chrome 2.3rd workspace.", Parsed("move", "chrome", 3)),
        ("Sarah move Chrome 2-3 workspace.", Parsed("move", "chrome", 3)),
        ("Sarah move Chrome to 3 workspace", Parsed("move", "chrome", 3)),
        ("Sarah move Chrome to the three work space", Parsed("move", "chrome", 3)),
        ("Sarah open Terminal on Shaken workspace.", Parsed("open", "terminal", 2)),
        ("Sarah open Terminal on Chicken Workspace.", Parsed("open", "terminal", 2)),
        ("Sarah move Chrome to fast display", Parsed("move", "chrome", display="primary")),
        ("Sarah move Chrome to the shaken screen", Parsed("move", "chrome", display="secondary")),
        ("Sarah move Chrome 2 chicken monitor", Parsed("move", "chrome", display="secondary")),
        ("Sarah move Chrome 2 second display", Parsed("move", "chrome", display="secondary")),
        ("Sarah move 2 second workspace", Parsed("move", "this window", 2)),
    ],
)
def test_parse_a_place_heard_wrong(text, expected):
    assert parse(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Sarah move Chrome to workspace two", Parsed("move", "chrome", 2)),
        ("Sarah move Chrome to workspace too", Parsed("move", "chrome", 2)),
        # this 2 is the workspace, not "to"
        ("Sarah move Chrome to workspace 2 second display", Parsed("move", "chrome", 2, "secondary")),
        ("Sarah move Chrome to display 2 first workspace", Parsed("move", "chrome", 1, "secondary")),
        ("Sarah open fast workspace", Parsed("open", "fast workspace")),
        ("Sarah open chicken screen", Parsed("open", "chicken screen")),
        ("Sarah open one workspace", Parsed("open", "one workspace")),
        ("Sarah move Chrome fast workspace", Parsed("other")),
    ],
)
def test_parse_takes_sound_alikes_only_where_a_place_belongs(text, expected):
    assert parse(text) == expected


@pytest.mark.parametrize(
    "said",
    [
        "close Chrome on chicken workspace", "close Chrome 2 second workspace", "close Chrome on fast screen",
        "close Chrome to 3 workspace", "minimize this window on shaken workspace", "maximize to first workspace",
        "quit Chrome 2 second workspace", "minimize Chrome 2 second workspace", "maximize Chrome 2 shaken screen",
        "restore Chrome 2 3rd workspace",
    ],
)
def test_a_window_action_with_a_misheard_place_is_not_a_command(said):
    assert parse(f"Sarah {said}") == Parsed("other")
