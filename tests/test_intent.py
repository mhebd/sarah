import pytest

from sarah.intent import Parsed, Refused, correction, has_wake_name, is_command, is_settings_request, parse, phrase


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
        ("Sarah what time is it", Parsed("time")),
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


def said(text):
    return parse(f"Hey Sarah, {text}")


@pytest.mark.parametrize(
    "text,expected",
    [
        ("make this small.", Parsed("shrink", "this")),
        ("make it smaller", Parsed("shrink", "it")),
        ("make this window smaller please", Parsed("shrink", "this window")),
        ("please make the terminal small", Parsed("shrink", "terminal")),
        ("make my Chrome window small", Parsed("shrink", "chrome")),
        ("make all Chrome windows smaller", Parsed("shrink", "chrome", every=True)),
        ("make Sarah Settings small", Parsed("shrink", "sarah settings")),
        ("make Terminal big", Parsed("maximize", "terminal")),
        ("make it bigger.", Parsed("maximize", "it")),
        ("can you make this window full screen", Parsed("maximize", "this window")),
        ("make Chrome fullscreen for me", Parsed("maximize", "chrome")),
    ],
)
def test_parse_making_a_window_smaller_or_bigger(text, expected):
    assert said(text) == expected


@pytest.mark.parametrize("text", ["show desktop", "show the desktop.", "minimize all windows", "minimise all the windows", "minimize all my windows please"])
def test_parse_showing_the_desktop(text):
    assert said(text) == Parsed("desktop")


@pytest.mark.parametrize(
    "text,expected",
    [
        ("switch to Chrome.", Parsed("switch", "chrome")),
        ("can you switch to the Google Chrome window", Parsed("switch", "google chrome")),
        ("switch to my terminal please", Parsed("switch", "terminal")),
        ("switch to Sarah Settings", Parsed("switch", "sarah settings")),
        ("switch to google workspace one", Parsed("switch", "google workspace one")),
        # "go to" is also how people talk, so the assistant says nothing if there is no such app
        ("go to Chrome", Parsed("switch", "chrome", option="go")),
        ("go to the files", Parsed("switch", "files", option="go")),
    ],
)
def test_parse_switching_to_an_app(text, expected):
    assert said(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("put Chrome on the left", Parsed("tile", "chrome", option="left")),
        ("move Chrome to the right side.", Parsed("tile", "chrome", option="right")),
        ("put this window on the left half", Parsed("tile", "this window", option="left")),
        ("move it to the right", Parsed("tile", "it", option="right")),
        ("put the Google Chrome window onto the left", Parsed("tile", "google chrome", option="left")),
        ("please move my terminal on to the right half please", Parsed("tile", "terminal", option="right")),
        ("move Sarah Settings to the left", Parsed("tile", "sarah settings", option="left")),
    ],
)
def test_parse_putting_a_window_on_one_side(text, expected):
    assert said(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("go to second workspace.", Parsed("workspace", workspace=2)),
        ("switch to the second work space", Parsed("workspace", workspace=2)),
        ("go to workspace 2", Parsed("workspace", workspace=2)),
        ("switch to workspace number three please", Parsed("workspace", workspace=3)),
        ("go to the 3rd workspace", Parsed("workspace", workspace=3)),
        ("go to workspace to", Parsed("workspace", workspace=2)),
        ("go to my first workspace", Parsed("workspace", workspace=1)),
        # a lost "to", and the sound-alikes of a Bangla accent
        ("go second workspace", Parsed("workspace", workspace=2)),
        ("go to fast workspace", Parsed("workspace", workspace=1)),
        ("switch to shaken workspace", Parsed("workspace", workspace=2)),
        ("go 2 second workspace", Parsed("workspace", workspace=2)),
        ("go to next workspace", Parsed("workspace", option="next")),
        ("switch to the previous workspace.", Parsed("workspace", option="previous")),
        ("go 2 next workspace", Parsed("workspace", option="next")),
        ("go next workspace", Parsed("workspace", option="next")),
    ],
)
def test_parse_going_to_a_workspace(text, expected):
    assert said(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("volume up.", Parsed("volume", option="up")),
        ("volume down", Parsed("volume", option="down")),
        ("turn up the volume", Parsed("volume", option="up")),
        ("turn down the volume please", Parsed("volume", option="down")),
        ("turn the volume up", Parsed("volume", option="up")),
        ("turn my volume down", Parsed("volume", option="down")),
        ("increase the volume", Parsed("volume", option="up")),
        ("decrease volume", Parsed("volume", option="down")),
        ("volume 50", Parsed("volume", amount=50)),
        ("volume 50%.", Parsed("volume", amount=50)),
        ("volume 50 percent", Parsed("volume", amount=50)),
        ("set the volume to fifty", Parsed("volume", amount=50)),
        ("turn the volume to twenty five percent", Parsed("volume", amount=25)),
        ("set volume to twenty-five", Parsed("volume", amount=25)),
        ("volume zero", Parsed("volume", amount=0)),
        ("volume one hundred", Parsed("volume", amount=100)),
        ("set the volume to a hundred per cent", Parsed("volume", amount=100)),
        ("mute.", Parsed("volume", option="mute")),
        ("unmute", Parsed("volume", option="unmute")),
        ("un-mute the sound", Parsed("volume", option="unmute")),
        ("mute the volume", Parsed("volume", option="mute")),
        ("brightness up", Parsed("brightness", option="up")),
        ("turn the brightness down", Parsed("brightness", option="down")),
        ("increase the brightness", Parsed("brightness", option="up")),
        ("brightness 70 percent", Parsed("brightness", amount=70)),
        ("set the brightness to seventy", Parsed("brightness", amount=70)),
    ],
)
def test_parse_volume_and_brightness(text, expected):
    assert said(text) == expected


@pytest.mark.parametrize(
    "text,option",
    [
        ("play", "play"), ("pause.", "pause"), ("resume", "play"), ("stop the music", "pause"),
        ("play music", "play"), ("pause the video", "pause"), ("resume the song", "play"), ("pause my music", "pause"),
        ("next song", "next"), ("next track", "next"), ("the next video please", "next"),
        ("previous song", "previous"), ("previous track.", "previous"), ("previous video", "previous"),
    ],
)
def test_parse_the_player(text, option):
    assert said(text) == Parsed("media", option=option)


@pytest.mark.parametrize(
    "text,expected",
    [
        ("dark mode on", Parsed("dark_mode", option="on")),
        ("dark mode off.", Parsed("dark_mode", option="off")),
        ("turn on dark mode", Parsed("dark_mode", option="on")),
        ("turn off the dark mode", Parsed("dark_mode", option="off")),
        ("turn dark mode on", Parsed("dark_mode", option="on")),
        ("light mode on", Parsed("dark_mode", option="off")),
        ("turn on light mode", Parsed("dark_mode", option="off")),
        ("do not disturb on", Parsed("quiet", option="on")),
        ("don't disturb off", Parsed("quiet", option="off")),
        ("turn on do not disturb", Parsed("quiet", option="on")),
        ("turn off do not disturb.", Parsed("quiet", option="off")),
        ("turn do not disturb on", Parsed("quiet", option="on")),
        ("take a screenshot", Parsed("screenshot")),
        ("take screen shot.", Parsed("screenshot")),
        ("lock the screen", Parsed("lock")),
        ("lock my computer", Parsed("lock")),
        ("lock screen", Parsed("lock")),
    ],
)
def test_parse_screen_and_notifications(text, expected):
    assert said(text) == expected


@pytest.mark.parametrize(
    "text,kind",
    [
        ("what time is it?", "time"), ("what's the time", "time"), ("whats the time", "time"),
        ("what is the time", "time"), ("what time's it", "time"), ("tell me the time", "time"),
        ("what's the date?", "date"), ("what is the date today", "date"), ("what day is it", "date"),
        ("what's today's date", "date"),
        ("battery", "battery"), ("how much battery is left?", "battery"), ("battery level", "battery"),
        ("cancel the timer", "cancel_timer"), ("stop the timer.", "cancel_timer"), ("cancel all timers", "cancel_timer"),
        ("how much time is left", "timer_left"), ("how much time is left on the timer?", "timer_left"),
        ("how much time's left", "timer_left"),
    ],
)
def test_parse_questions_and_timers(text, kind):
    assert said(text) == Parsed(kind)


@pytest.mark.parametrize(
    "text,seconds",
    [
        ("set a timer for 10 minutes.", 600),
        ("set a timer for ten minutes", 600),
        ("set timer for 1 minute", 60),
        ("set a 10-minute timer", 600),
        ("10 minute timer", 600),
        ("start a timer for 5 minutes", 300),
        ("timer for 90 seconds", 90),
        ("set a timer for 1 hour 30 minutes", 5400),
        ("set a timer for 1 hour and 30 minutes", 5400),
        ("set a timer for one hour, thirty minutes please", 5400),
        ("set a timer for half an hour", 1800),
        ("set a timer for an hour", 3600),
        ("set a minute timer", 60),
        ("set a timer for twenty five seconds", 25),
        ("set a timer for 120 minutes", 7200),
        ("set a timer for 30 hours", 108000),  # too long: the timer says so
    ],
)
def test_parse_setting_a_timer(text, seconds):
    assert said(text) == Parsed("timer", amount=seconds)


@pytest.mark.parametrize(
    "text",
    [
        "play despacito", "volume of the box", "pause for a second and listen", "what time is it in London",
        "go to sleep", "go to hell", "go to bed", "make coffee", "make terminal", "put chrome on the left display",
        "stop", "next", "stop it", "volume", "volume 150", "volume 1.5", "volume up a lot", "brightness of the sun",
        "set a timer", "set a timer for 10", "set a timer for 1.5 hours", "set a timer for 1:30", "timer",
        "switch to this window", "switch to it", "switch to the second display", "switch to next window",
        "switch to Chrome on second workspace", "go to workspace", "go to the next", "go home", "go to the main display",
        "switch off", "lock the door", "take a picture", "dark mode", "light mode off", "do not disturb",
        "don't disturb me", "show me the desktop photos", "put all windows on the left", "make all windows small",
        "make all windows but Terminal small", "make the second workspace big", "put Chrome left", "mute yourself",
        "what is the battery made of", "tell me the time in Dhaka", "cancel", "make small",
    ],
)
def test_what_does_not_fit_exactly_is_not_a_command(text):
    assert said(text) == Parsed("other")


@pytest.mark.parametrize(
    "text,expected",
    [
        # names are not repaired or taken for the new words
        ("open Timer", Parsed("open", "timer")),
        ("start Pomodoro timer", Parsed("open", "pomodoro timer")),
        ("open Battery Monitor", Parsed("open", "battery monitor")),
        ("open Downloads folder", Parsed("open", "downloads folder")),
        ("open the Downloads", Parsed("open", "downloads")),
        ("close Music", Parsed("close", "music")),
    ],
)
def test_the_older_commands_are_understood_as_before(text, expected):
    assert said(text) == expected


# what the recogniser made of these commands, mostly in the Bangla voice, where nothing else fits
@pytest.mark.parametrize("said,parsed", [
    ("make this window solar", Parsed("shrink", "this window")),
    ("brighten this down", Parsed("brightness", option="down")),
    ("brighten us down", Parsed("brightness", option="down")),
    ("brighten is down", Parsed("brightness", option="down")),
    ("brightenish down", Parsed("brightness", option="down")),
    ("hot time is it", Parsed("time")),
    ("good time is it", Parsed("time")),
    ("hold time is hit", Parsed("time")),
    ("set our timer for 10 minutes", Parsed("timer", amount=600)),
    ("set R timer for 10 minutes", Parsed("timer", amount=600)),
    ("set Art Timer for 10 minutes", Parsed("timer", amount=600)),
    ("take our screen shot", Parsed("screenshot")),
    ("open Down Modes folder", Parsed("open", "downloads folder")),
    ("open Downer's folder", Parsed("open", "downloads folder")),
])
def test_sound_alikes_are_put_right_in_their_own_place(said, parsed):
    assert parse(f"Hey Sarah, {said}.") == parsed


@pytest.mark.parametrize("said", [
    "make terminal solar", "make this window solar powered", "brighten up my day", "what a good time it is",
    "good time", "our timer is broken", "take our picture",
    # lock and mute are never guessed, nor anything whose wrong result annoys
    "load the screen", "a mute", "on mute", "do not disturb her on", "next Sean",
])
def test_no_other_sound_alike_is_guessed(said):
    assert parse(f"Hey Sarah, {said}.").kind == "other"


def test_only_a_folder_is_taken_for_downloads():
    assert parse("Sarah open down modes") == Parsed("open", "down modes")


@pytest.mark.parametrize(
    "said",
    [
        "Mix song.", "mix song please", "MIX SONG", "Hey Sarah, mix song.", "Sarah, please mix song for me",
        "Sara can you mix song please", "so anyway, hey Sarah: mix, song!",
    ],
)
def test_ways_of_saying_one_phrase(said):
    assert phrase(said) == "mix song"
    assert phrase(phrase(said)) == "mix song"


@pytest.mark.parametrize("said", ["", "   ", "...", "Hey Sarah.", "hey", "please", "for me please", "Sarah, please"])
def test_a_phrase_with_nothing_in_it(said):
    assert phrase(said) == ""


def test_the_phrase_is_what_follows_the_name_the_parser_takes():
    assert phrase("Sarah open Sarah Settings") == "open sarah settings"
    assert phrase("tell Sarah a joke") == "a joke"


def apps(*names):
    return lambda name: name in names


@pytest.mark.parametrize(
    "said,a_command",
    [
        ("next song", True), ("open photoshop", True), ("close chrome", True), ("switch to nothing", True),
        ("go to chrome", True), ("go to sarah settings", True), ("go to fars workspace", False),
        ("mix song", False), ("hey", False), ("", False),
    ],
)
def test_what_counts_as_a_command(said, a_command):
    assert is_command(parse(f"Sarah {said}"), apps("chrome")) is a_command


@pytest.mark.parametrize(
    "heard,understand,kept",
    [
        ("Hey Sarah, mix song.", "next song", ("mix song", "next song")),
        ("MIX SONG please", "Hey Sarah, Next Song!", ("mix song", "next song")),
        ("mix song", "Sarah, please open Claude for me", ("mix song", "open claude")),
        ("mix song", "open Sarah settings", ("mix song", "open sarah settings")),
        ("mix song", "hey sarah open Sarah Settings", ("mix song", "open sarah settings")),
        ("go to fars workspace", "go to first workspace", ("go to fars workspace", "go to first workspace")),
        ("mix song", "open photoshop", ("mix song", "open photoshop")),  # "couldn't find" says so when used
    ],
)
def test_what_may_be_taught(heard, understand, kept):
    said, meant, command = correction(heard, understand, apps("chrome"))
    assert (said, meant) == kept
    assert command == parse(f"Sarah {meant}")


@pytest.mark.parametrize(
    "heard,understand,reason",
    [
        ("", "next song", "Type what SARAH hears"),
        ("Hey Sarah, please", "next song", "Type what SARAH hears"),
        ("next song", "pause", "already understands"),
        ("Hey Sarah, close Chrome", "pause", "already understands"),
        ("go to chrome", "pause", "already understands"),
        ("mix song", "", "Type the command"),
        ("mix song", "Hey Sarah", "Type the command"),
        ("mix song", "sing a song", "not a command"),
        ("mix song", "mix song", "not a command"),
        ("mix song", "go to mars", "not a command"),
        ("mix song", "close chrome", "never close"),
        ("mix song", "quit chrome", "never close"),
        ("mix song", "close all chrome windows", "never close"),
        ("mix song", "Sarah close this window", "never close"),
        ("mix song", "cancel my reminders", "never cancel reminders"),
        ("mix song", "cancel the last reminder", "never cancel reminders"),
        ("mix song", "Sarah delete all reminders", "never cancel reminders"),
    ],
)
def test_what_may_not_be_taught(heard, understand, reason):
    with pytest.raises(Refused, match=reason):
        correction(heard, understand, apps("chrome"))


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Hey Sarah, take a note buy milk and Eggs.", Parsed("note", "buy milk and Eggs")),
        ("Sarah, take a note.", Parsed("note")),
        ("Sarah can you make a note that the Rent is due", Parsed("note", "the Rent is due")),
        ("Sarah, note down: call Rahim", Parsed("note", "call Rahim")),
        ("Sarah, write down open Chrome", Parsed("note", "open Chrome")),
        ("Sarah, take a note tell Sarah to close the door", Parsed("note", "tell Sarah to close the door")),
        ("Sarah, take a note the cake is for me", Parsed("note", "the cake is for me")),
        ("Sarah, open my notes.", Parsed("open_notes")),
        ("Sarah, show my notes please", Parsed("open_notes")),
        ("Sarah open Notes", Parsed("open", "notes")),
        ("Sarah open the notes", Parsed("open", "notes")),
        ("Sarah what are my reminders?", Parsed("reminders")),
        ("Sarah, show me my reminders", Parsed("reminders")),
        ("Sarah what reminders do I have", Parsed("reminders")),
        ("Sarah cancel my reminders", Parsed("cancel_reminders", option="all")),
        ("Sarah cancel all reminders please", Parsed("cancel_reminders", option="all")),
        ("Sarah cancel the last reminder", Parsed("cancel_reminders", option="last")),
        ("Sarah cancel the reminder", Parsed("cancel_reminders", option="last")),  # the less destructive one
        ("Sarah cancel the timer", Parsed("cancel_timer")),
        ("Sarah what time is it", Parsed("time")),
        ("Sarah set a timer for 5 minutes", Parsed("timer", amount=300)),
    ],
)
def test_parse_notes_and_reminders(text, expected):
    assert parse(text) == expected


@pytest.mark.parametrize(
    "text,said",
    [
        ("Hey Sarah, remind me at 5:30 PM to call Rahim.", "remind me at 5:30 PM to call Rahim."),
        ("Sarah, please remind me to call Sarah at 5", "please remind me to call Sarah at 5"),
        ("Sarah remind me to open Chrome in 10 minutes", "remind me to open Chrome in 10 minutes"),
        ("Sarah remind me at 5 to get a gift for me", "remind me at 5 to get a gift for me"),
    ],
)
def test_a_reminder_keeps_what_was_said(text, said):
    assert parse(text) == Parsed("reminder", said=said)


@pytest.mark.parametrize(
    "text,said",
    [
        ("Sarah, what is 15% of 2,400?", "what is 15% of 2,400?"),
        ("Sarah what's 2.5 times 4", "what's 2.5 times 4"),
        ("Sarah, how much is 100 divided by 4 for me", "how much is 100 divided by 4"),
        ("Hey Sarah, 5 squared.", "5 squared."),
        ("Sarah 25 + 17 - 3", "25 + 17 - 3"),
        ("Sarah, what is five plus five please", "what is five plus five"),
    ],
)
def test_a_sum_keeps_its_signs(text, said):
    assert parse(text) == Parsed("sum", said=said)


@pytest.mark.parametrize(
    "text",
    ["Sarah what is for lunch", "Sarah what is 5", "Sarah five times a day", "Sarah what is the time of the train",
     "Sarah remind him at 5", "Sarah take notes", "Sarah I will take a note of that"],
)
def test_other_talk_is_still_no_command(text):
    assert parse(text).kind == "other"


def test_the_phrase_of_a_free_request_starts_at_the_first_name():
    assert phrase("Sarah, take a note call Sarah tomorrow") == "take a note call sarah tomorrow"


@pytest.mark.parametrize(
    "heard,understand,meant",
    [
        ("some some", "what is 2.5 times 4", "what is 2.5 times 4"),
        ("memo", "Hey Sarah, take a note buy Milk", "take a note buy Milk"),
        ("ping", "Sarah, remind me at 5:30 PM to stretch", "remind me at 5:30 PM to stretch"),
        ("diary", "open my notes", "open my notes"),
    ],
)
def test_a_correction_to_a_daily_task_keeps_its_words(heard, understand, meant):
    said, kept, command = correction(heard, understand, lambda name: False)
    assert (said, kept) == (heard, meant) and command == parse(f"Sarah {meant}")


@pytest.mark.parametrize(
    "heard", ["Sarah what is 2.5 plus 3", "Sarah take a note", "remind me at 5 to eat", "what are my reminders"]
)
def test_a_daily_task_is_not_taught_over(heard):
    with pytest.raises(Refused, match="already understands"):
        correction(heard, "next song", lambda name: False)


@pytest.mark.parametrize(
    "text,kind",
    [
        ("how much space is left", "disk"), ("how much space is left?", "disk"), ("how much space's left", "disk"),
        ("how much disk space is left", "disk"), ("how much disk space is free", "disk"),
        ("how much disk space is used", "disk"), ("how much storage is left", "disk"),
        ("how much storage is free", "disk"), ("how much storage is used", "disk"), ("how much space is free", "disk"),
        ("how much disc space is left", "disk"), ("how much storage space is left", "disk"),
        ("how much space is left on the disk?", "disk"), ("how much space is left on my PC", "disk"),
        ("disk space", "disk"), ("Disc space.", "disk"), ("storage", "disk"), ("my storage please", "disk"),
        ("how much memory is used", "memory"), ("how much memory is free", "memory"),
        ("how much memory is left?", "memory"), ("how much memory is being used", "memory"),
        ("how much RAM is used", "memory"), ("how much ram is free", "memory"), ("how much R.A.M. is left", "memory"),
        ("memory usage", "memory"), ("RAM usage.", "memory"),
        ("computer status", "computer"), ("PC status", "computer"), ("P.C. status?", "computer"),
        ("system status", "computer"), ("how is my computer", "computer"), ("how is my computer doing?", "computer"),
        ("how's my PC", "computer"), ("how is my pc doing", "computer"), ("how's the computer doing", "computer"),
        ("please tell me how is my computer", "other"),
    ],
)
def test_parse_questions_about_the_computer(text, kind):
    assert said(text) == Parsed(kind)


@pytest.mark.parametrize(
    "text",
    [
        "how much space do we need", "how much space is there in this room", "how much space is left in the box",
        "how much memory do you have", "how much RAM should I buy", "space", "memory", "the memory", "status",
        "what is your status", "how are you doing", "how is your computer", "how is the computer science class",
        "the computer status is green today", "disk", "how much does storage cost", "storage is left",
        "how much is left",
    ],
)
def test_talk_about_space_and_memory_is_not_a_command(text):
    assert said(text) == Parsed("other")


@pytest.mark.parametrize(
    "text,expected",
    [
        ("how much time is left", Parsed("timer_left")),
        ("how much battery is left", Parsed("battery")),
        ("how much is 12 times 8", Parsed("sum", said="how much is 12 times 8")),
        ("lock the computer", Parsed("lock")),
        ("open Disk Usage Analyzer", Parsed("open", "disk usage analyzer")),
        ("open Storage", Parsed("open", "storage")),
        ("close System Monitor", Parsed("close", "system monitor")),
        ("go to second workspace", Parsed("workspace", workspace=2)),
        ("move this window to next workspace", Parsed("other")),
        ("go to next workspace", Parsed("workspace", option="next")),
    ],
)
def test_the_older_commands_stay_as_they_were_beside_the_computers(text, expected):
    assert said(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("turn off Wi-Fi.", Parsed("wifi", option="off")),
        ("Hey Sarah, turn the WiFi on please", Parsed("wifi", option="on")),
        ("Sarah, Wi Fi off", Parsed("wifi", option="off")),
        ("switch on Wi-Fi", Parsed("wifi", option="on")),
        ("turn Wi-Fi on", Parsed("wifi", option="on")),
        ("Wi-Fi on", Parsed("wifi", option="on")),
        ("enable Wi-Fi", Parsed("wifi", option="on")),
        ("disable the Wi-Fi", Parsed("wifi", option="off")),
        ("Sarah, disable Blue Tooth", Parsed("bluetooth", option="off")),
        ("turn on Bluetooth", Parsed("bluetooth", option="on")),
        ("switch off the bluetooth please", Parsed("bluetooth", option="off")),
        ("turn Bluetooth off.", Parsed("bluetooth", option="off")),
        ("blue tooth on", Parsed("bluetooth", option="on")),
        ("enable blue tooth", Parsed("bluetooth", option="on")),
    ],
)
def test_parse_wifi_and_bluetooth(text, expected):
    assert said(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Wi-Fi", "Bluetooth", "WiFi", "turn off Wi-Fi in the office", "turn on Bluetooth headphones",
        "open Bluetooth", "Wi-Fi Office 5G", "connect to Wi-Fi", "turn on the Bluetooth mouse",
    ],
)
def test_a_mention_of_wifi_or_bluetooth_is_not_a_switch(text):
    assert said(text).kind not in ("wifi", "bluetooth")
