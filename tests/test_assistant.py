import numpy as np
import pytest

from sarah.apps import App
from sarah.assistant import NO_EXTENSION, Actions, Assistant
from sarah.audio import FRAME
from sarah.config import Config
from sarah.folders import Folder
from sarah.outcome import Outcome
from sarah.replies import in_language
from sarah.timers import Timers
from sarah.windows import WindowsUnavailable

CLAUDE = App("com.anthropic.Claude.desktop", "Claude")
APPS = {"claude": CLAUDE}
QUIET = np.zeros(FRAME, dtype=np.int16)
TALK = np.full(FRAME, 100, dtype=np.int16)
WAKE = np.full(FRAME, 7, dtype=np.int16)  # the frame on which the fake detector fires


def translated(message):
    assert in_language("bn", message) != message, f"no Bangla for: {message}"


class Rig:
    def __init__(self, transcripts, launches=True, config=Config(), apps=APPS, find=None, **options):
        self.transcripts = list(transcripts)
        self.heard, self.launched, self.said, self.popups, self.events = [], [], [], [], []
        self.flushes = self.resets = 0
        self.opened = []  # replies that say an app is opening
        self.teachable = []  # what the popups with a Teach button would teach
        self.yeses = []  # the functions of the popups with a Yes button
        self.dropped = 0  # questions about a guess taken away
        self.chimes = 0
        self.reminded = []  # reminders that came due, each time
        rig = self

        class Wake:
            def process(self, frame, speaking):
                return "hey sarah" if frame[0] == 7 else None

            def reset(self):
                rig.resets += 1

        class Feedback:
            @staticmethod
            def say(message, popup=None):
                translated(message)
                rig.said.append(message)
                if popup is not None:  # a popup that holds more than is said
                    translated(popup)
                    rig.popups.append(popup)

            @staticmethod
            def notify(message, teach=None, yes=None):
                translated(message)
                rig.popups.append(message)
                if teach is not None:
                    rig.teachable.append(teach)
                if yes is not None:
                    rig.yeses.append(yes)

            @staticmethod
            def opened(message):
                translated(message)
                rig.said.append(message)
                rig.opened.append(message)

            @staticmethod
            def chime():
                rig.chimes += 1

            @staticmethod
            def drop_question():
                rig.dropped += 1

            @staticmethod
            def remind(messages):
                for message in messages:
                    translated(message)
                rig.reminded.append(list(messages))

        def transcribe(audio):
            self.heard.append(audio)
            return self.transcripts.pop(0)

        def launch(app):
            self.launched.append(app)
            return launches

        def flush():
            self.flushes += 1

        def find_app(name, exact=False):
            self.exact = exact
            return find(name, exact) if find else apps.get(name)

        self.assistant = Assistant(
            Wake(),
            lambda frame: bool(frame.any()),
            transcribe,
            find_app,
            launch,
            Feedback(),
            flush,
            config,
            report=self.events.append,
            **options,
        )

    def feed(self, *frames):
        for frame in frames:
            self.assistant.feed(frame)
        return self


def command(transcripts, **options):
    """Wake, a little speech, then silence."""
    return Rig(transcripts, **options).feed(WAKE, *[TALK] * 5, *[QUIET] * 10)


def test_opens_the_app():
    rig = command(["Hey Sarah, open Claude"])
    assert rig.launched == [CLAUDE]
    assert rig.said == ["Opening Claude"]
    assert rig.assistant.state == "idle"
    assert rig.flushes == 1 and rig.resets == 1


def test_keeps_the_audio_from_before_the_wake():
    rig = Rig(["Hey Sarah open Claude"]).feed(*[TALK] * 40, WAKE, *[QUIET] * 10)
    assert len(rig.heard[0]) == (25 + 10) * FRAME  # two seconds before, then the rest


def test_ignores_a_command_without_the_name():
    rig = command(["open Claude"])
    assert rig.launched == [] and rig.said == [] and rig.popups == []
    assert rig.assistant.state == "idle"
    assert rig.flushes == 0 and rig.resets == 1
    assert any("ignored" in event for event in rig.events)


def test_explain_shows_what_was_ignored_in_a_popup():
    rig = command(["open Claude"], explain=True)
    assert rig.popups == ["Ignored, no 'Sarah' heard: open Claude"]
    assert not any("open Claude" in event for event in rig.events)


def test_waits_through_a_pause_after_the_name():
    rig = Rig(["Hey Sarah", "Hey Sarah open Claude"]).feed(WAKE, *[QUIET] * 10)
    assert rig.assistant.state == "capturing"
    rig.feed(*[QUIET] * 8, *[TALK] * 5, *[QUIET] * 10)
    assert rig.launched == [CLAUDE]


def test_gives_up_quietly_when_no_command_follows():
    rig = Rig(["Hey Sarah"]).feed(WAKE, *[QUIET] * 70)
    assert rig.assistant.state == "idle"
    assert rig.launched == [] and rig.said == [] and rig.popups == []
    assert len(rig.heard) == 1


def test_unknown_app():
    rig = command(["Hey Sarah open photoshop"])
    assert rig.said == ["I couldn't find photoshop"] and rig.launched == []


def test_app_that_will_not_start():
    rig = command(["Hey Sarah open Claude"], launches=False)
    assert rig.said == ["I couldn't open Claude"]


def test_shows_what_was_heard_when_it_is_not_a_command():
    rig = command(["Hey Sarah what is the weather"])
    assert rig.popups == ["Heard: Hey Sarah what is the weather"] and rig.said == []


def test_stops_listening_when_speech_never_ends():
    rig = Rig(["Hey Sarah open Claude"]).feed(WAKE, *[TALK] * 100)
    assert len(rig.heard) == 1 and rig.launched == [CLAUDE]


def test_prints_nothing_that_was_heard(capsys, caplog):
    rig = command(["Hey Sarah what is my secret"])
    out = capsys.readouterr()
    assert "secret" not in out.out + out.err + caplog.text + " ".join(rig.events)


def test_task_off_says_so_and_opens_nothing():
    rig = command(["Hey Sarah open Claude"], config=Config(tasks={"open_apps": False}))
    assert rig.said == ["Opening apps is turned off"] and rig.launched == []


def test_settings_opens_even_with_open_apps_off():
    opened = []
    rig = command(
        ["Sarah, open SARAH Settings"],
        config=Config(tasks={"open_apps": False}),
        open_settings=lambda: opened.append(1) or True,
    )
    assert opened == [1] and rig.said == ["Opening SARAH Settings"] and rig.launched == []
    assert rig.flushes == 1


def test_says_when_settings_cannot_be_opened():
    rig = command(["Sarah, open SARAH Settings"])
    assert rig.said == ["I couldn't open SARAH Settings"]


@pytest.mark.parametrize(
    "heard,opened",
    [
        ("Hey Sarah open Claude", ["Opening Claude"]),
        ("Sarah, open SARAH Settings", ["Opening SARAH Settings"]),
        ("Hey Sarah open photoshop", []),
    ],
)
def test_only_a_successful_opening_uses_the_opening_reply(heard, opened):
    assert command([heard], open_settings=lambda: True).opened == opened


class Windows:
    """A stand-in for Placer: records what was asked and answers with `problem`."""

    def __init__(self, problem=None, broken=False):
        self.problem, self.broken, self.calls = problem, broken, []

    def _answer(self, *call):
        if self.broken:
            raise WindowsUnavailable("no extension")
        self.calls.append(call)
        return self.problem

    def snapshot(self):
        if self.broken:
            raise WindowsUnavailable("no extension")
        return {1, 2}

    def place_new(self, *args):
        return self._answer("new", *args)

    def move(self, *args):
        return self._answer("move", *args)

    def act(self, *args):
        return self._answer(*args)

    def workspace_there(self, number):
        if self.broken:
            raise WindowsUnavailable("no extension")
        return min(number, 3)  # there are three

    def show_desktop(self):
        return self._answer("desktop")

    def go_to_workspace(self, number, step=0):
        return self._answer("workspace", number, step)

    def tile(self, *args):
        return self._answer("tile", *args)

    def switch(self, *args):
        return self._answer("switch", *args)


def test_opens_on_a_workspace_and_display():
    windows = Windows()
    rig = command(["Sarah open Claude on workspace two, secondary display"], windows=windows)
    assert rig.launched == [CLAUDE] and rig.said == ["Opening Claude"]
    assert windows.calls == [("new", CLAUDE.id, "Claude", {1, 2}, 2, "secondary")]


def test_plain_opening_leaves_windows_alone():
    windows = Windows(broken=True)
    assert command(["Sarah open Claude"], windows=windows).said == ["Opening Claude"]


def test_a_placing_problem_is_said_after_opening():
    rig = command(["Sarah open Claude on second display"], windows=Windows("There is no second display"))
    assert rig.said == ["Opening Claude", "There is no second display"]


@pytest.mark.parametrize("text", ["Sarah open Claude on second workspace", "Sarah move Claude to second workspace"])
def test_without_the_extension_it_says_how_to_get_it(text):
    rig = command([text], windows=Windows(broken=True))
    assert rig.said[-1] == NO_EXTENSION
    assert rig.launched == ([CLAUDE] if "open" in text else [])


def test_moves_an_open_app():
    windows = Windows()
    rig = command(["Sarah move Claude to second workspace"], windows=windows)
    assert windows.calls == [("move", CLAUDE.id, "Claude", 2, None)]
    assert rig.launched == [] and rig.opened == ["Moving Claude"]


@pytest.mark.parametrize("said", ["this window", "it", "the current window", "that window", "my window", "the active window"])
def test_moves_the_window_in_use(said):
    windows = Windows()
    command([f"Sarah move {said} to primary display"], windows=windows)
    assert windows.calls[0][1] is None and windows.calls[0][3:] == (None, "primary")


def test_a_move_problem_is_said_alone():
    rig = command(["Sarah move Claude to second workspace"], windows=Windows("Claude isn't open"))
    assert rig.said == ["Claude isn't open"] and rig.opened == []


def test_cannot_move_an_unknown_app():
    windows = Windows()
    rig = command(["Sarah move photoshop to second workspace"], windows=windows)
    assert rig.said == ["I couldn't find photoshop"] and windows.calls == []


def test_move_windows_switched_off():
    windows, off = Windows(), Config(tasks={"move_windows": False})
    moved = command(["Sarah move Claude to second workspace"], windows=windows, config=off)
    assert moved.said == ["Moving windows is turned off"]
    opened = command(["Sarah open Claude on second workspace"], windows=windows, config=off)
    assert opened.launched == [CLAUDE]
    assert opened.said == ["Opening Claude", "Moving windows is turned off"]
    assert windows.calls == []


@pytest.mark.parametrize(
    "said,call,reply",
    [
        ("close Claude", ("close", CLAUDE.id, "Claude", False), "Closing Claude"),
        ("close all Claude windows", ("close", CLAUDE.id, "Claude", True), "Closing Claude"),
        ("minimize Claude", ("minimize", CLAUDE.id, "Claude", False), "Minimizing Claude"),
        ("maximize this window", ("maximize", None, "this window", False), "Maximizing this window"),
        ("restore Claude", ("restore", CLAUDE.id, "Claude", False), "Restoring Claude"),
        ("close Sarah Settings", ("close", "org.sarah.Settings.desktop", "SARAH Settings", False), "Closing SARAH Settings"),
    ],
)
def test_window_actions(said, call, reply):
    windows = Windows()
    rig = command([f"Sarah {said}"], windows=windows)
    assert windows.calls == [call] and rig.launched == []
    assert rig.said == rig.opened == [reply]


def test_a_window_action_problem_is_said_alone():
    rig = command(["Sarah close Claude"], windows=Windows("Claude isn't open"))
    assert rig.said == ["Claude isn't open"] and rig.opened == []


def test_window_action_on_an_unknown_app_or_without_the_extension():
    windows = Windows()
    assert command(["Sarah close photoshop"], windows=windows).said == ["I couldn't find photoshop"]
    assert windows.calls == []
    assert command(["Sarah close Claude"], windows=Windows(broken=True)).said == [NO_EXTENSION]


@pytest.mark.parametrize(
    "key,said,reply",
    [
        ("close_apps", "close Claude", "Closing apps is turned off"),
        ("window_size", "minimize Claude", "Minimizing and maximizing is turned off"),
        ("window_size", "maximize Claude", "Minimizing and maximizing is turned off"),
        ("window_size", "restore Claude", "Minimizing and maximizing is turned off"),
    ],
)
def test_window_actions_switched_off(key, said, reply):
    windows = Windows()
    off = Config(tasks={key: False})
    assert command([f"Sarah {said}"], windows=windows, config=off).said == [reply] and windows.calls == []
    other = {"close_apps": "minimize Claude", "window_size": "close Claude"}[key]
    command([f"Sarah {other}"], windows=windows, config=off)
    assert len(windows.calls) == 1  # each switch is for its own commands only


@pytest.mark.parametrize("verb,exact", [("open", False), ("minimize", False), ("close", True)])
def test_closing_takes_no_near_miss_of_a_name(verb, exact):
    assert command([f"Sarah {verb} Claude"], windows=Windows()).exact is exact


def test_the_app_means_the_window_in_use():
    windows = Windows()
    command(["Sarah close the app"], windows=windows)
    assert windows.calls == [("close", None, "this window", False)]


@pytest.mark.parametrize(
    "said,call,reply",
    [
        ("make Claude small", ("shrink", CLAUDE.id, "Claude", False), "Making Claude small"),
        ("make this window smaller", ("shrink", None, "this window", False), "Making this window small"),
        ("make all Claude windows small", ("shrink", CLAUDE.id, "Claude", True), "Making Claude small"),
        ("make Claude full screen", ("maximize", CLAUDE.id, "Claude", False), "Maximizing Claude"),
        ("put Claude on the left", ("tile", CLAUDE.id, "Claude", "left"), "Moving Claude"),
        ("move this window to the right half", ("tile", None, "this window", "right"), "Moving this window"),
        ("switch to Claude", ("switch", CLAUDE.id, "Claude"), "Switching to Claude"),
        ("go to Claude", ("switch", CLAUDE.id, "Claude"), "Switching to Claude"),
        ("switch to Sarah Settings", ("switch", "org.sarah.Settings.desktop", "SARAH Settings"), "Switching to SARAH Settings"),
        ("go to Sarah Settings", ("switch", "org.sarah.Settings.desktop", "SARAH Settings"), "Switching to SARAH Settings"),
        ("make Sarah Settings small", ("shrink", "org.sarah.Settings.desktop", "SARAH Settings", False), "Making SARAH Settings small"),
        ("show the desktop", ("desktop",), "Showing the desktop"),
        ("go to second workspace", ("workspace", 2, 0), "Going to workspace 2"),
        ("go to next workspace", ("workspace", None, 1), "Going to the next workspace"),
        ("switch to the previous workspace", ("workspace", None, -1), "Going to the previous workspace"),
    ],
)
def test_the_new_window_commands(said, call, reply):
    windows = Windows()
    rig = command([f"Sarah {said}"], windows=windows)
    assert windows.calls == [call] and rig.launched == []
    assert rig.said == rig.opened == [reply] and rig.flushes == 1
    problem = command([f"Sarah {said}"], windows=Windows("There is no window to move"))
    assert problem.said == ["There is no window to move"] and problem.opened == []
    assert command([f"Sarah {said}"], windows=Windows(broken=True)).said == [NO_EXTENSION]


@pytest.mark.parametrize(
    "key,said,reply",
    [
        ("window_size", "make Claude small", "Minimizing and maximizing is turned off"),
        ("window_size", "show desktop", "Minimizing and maximizing is turned off"),
        ("move_windows", "switch to Claude", "Moving windows is turned off"),
        ("move_windows", "go to Claude", "Moving windows is turned off"),
        ("move_windows", "put Claude on the left", "Moving windows is turned off"),
        ("move_windows", "go to next workspace", "Moving windows is turned off"),
    ],
)
def test_the_new_window_commands_switched_off(key, said, reply):
    windows = Windows()
    rig = command([f"Sarah {said}"], windows=windows, config=Config(tasks={key: False}))
    assert rig.said == [reply] and rig.opened == [] and windows.calls == []


def test_past_the_last_workspace_the_reply_names_the_one_gone_to():
    windows = Windows()
    rig = command(["Sarah go to workspace 9"], windows=windows)
    assert rig.said == ["Going to workspace 3"] and windows.calls == [("workspace", 3, 0)]


@pytest.mark.parametrize("said", ["switch to Claude", "go to Claude"])
def test_switching_takes_no_near_miss_of_a_name(said):
    assert command([f"Sarah {said}"], windows=Windows()).exact is True


@pytest.mark.parametrize("config", [Config(), Config(tasks={"move_windows": False})])
def test_go_to_something_that_is_no_app_is_not_a_command(config):
    windows = Windows()
    rig = command(["Sarah go to the kitchen"], windows=windows, config=config)
    assert rig.popups == ["Heard: Sarah go to the kitchen"] and rig.said == [] and windows.calls == []


def test_switch_to_something_that_is_no_app_says_so():
    windows = Windows()
    assert command(["Sarah switch to photoshop"], windows=windows).said == ["I couldn't find photoshop"]
    assert windows.calls == []


class Fakes:
    """The system actions and folders: they record what was asked."""

    def __init__(self, ok=True, folders=("downloads", "documents", "music", "home", "desktop"), opens=True, timers=None):
        self.calls, self.ok, self.folders, self.opens = [], ok, folders, opens
        self.actions = Actions(
            volume=lambda option, amount: self._do("Volume 40 percent", "volume", option, amount),
            media=lambda option: self._do("Paused", "media", option),
            brightness=lambda option, amount: self._do("Brightness 40 percent", "brightness", option, amount),
            dark_mode=lambda on: self._do("Dark mode is on", "dark_mode", on),
            quiet=lambda on: self._do("Do not disturb is on", "quiet", on),
            wifi=lambda on: self._do("Wi-Fi is on", "wifi", on),
            bluetooth=lambda on: self._do("Bluetooth is on", "bluetooth", on),
            screenshot=lambda: self._do("Screenshot saved", "screenshot"),
            lock=lambda: self._do("Locking the screen", "lock"),
            time=lambda: self._do("It's 3:45 PM", "time"),
            date=lambda: self._do("It's Wednesday, 30 December", "date"),
            battery=lambda: self._do("The battery is at 80 percent", "battery"),
            disk=lambda: self._do("120 gigabytes of 250 are free on the disk", "disk"),
            memory=lambda: self._do("6.2 gigabytes of 15.5 of memory are used, 9.3 are free", "memory"),
            computer=lambda: self._do(
                "120 gigabytes of 250 are free on the disk. 6.2 gigabytes of 15.5 of memory are used, 9.3 are free",
                "computer",
            ),
            timers=timers or self,
            find_folder=self._find_folder,
            open_folder=lambda folder: self._do("", "open_folder", folder.name).ok and self.opens,
        )

    def _do(self, reply, *call):
        self.calls.append(call)
        return Outcome(self.ok, reply)

    def _find_folder(self, name):
        return Folder(name.capitalize(), f"/home/someone/{name}") if name in self.folders else None

    def start(self, seconds):
        return self._do("Timer set for 10 minutes", "start", seconds)

    def cancel(self):
        return self._do("The timer is cancelled", "cancel")

    def left(self):
        return self._do("5 minutes left", "left")

    def due(self):
        return []


# said, the action asked for, and whether the reply is an answer, always shown
ACTIONS = [
    ("volume up", ("volume", "up", None), False),
    ("volume 50", ("volume", "", 50), False),
    ("mute", ("volume", "mute", None), False),
    ("next song", ("media", "next"), False),
    ("turn down the brightness", ("brightness", "down", None), False),
    ("set the brightness to 30", ("brightness", "", 30), False),
    ("dark mode on", ("dark_mode", True), False),
    ("turn off dark mode", ("dark_mode", False), False),
    ("do not disturb on", ("quiet", True), False),
    ("do not disturb off", ("quiet", False), False),
    ("turn off Wi-Fi", ("wifi", False), False),
    ("switch Bluetooth on", ("bluetooth", True), False),
    ("take a screenshot", ("screenshot",), False),
    ("lock the screen", ("lock",), False),
    ("what time is it", ("time",), True),
    ("what's the date", ("date",), True),
    ("battery", ("battery",), True),
    ("how much space is left", ("disk",), True),
    ("how much memory is used", ("memory",), True),
    ("computer status", ("computer",), True),
    ("set a timer for 10 minutes", ("start", 600), False),
    ("cancel the timer", ("cancel",), False),
    ("how much time is left", ("left",), True),
]
OFF = {
    "volume": ("sound", "Volume and media is turned off"),
    "media": ("sound", "Volume and media is turned off"),
    "brightness": ("desktop", "Screen and notifications is turned off"),
    "dark_mode": ("desktop", "Screen and notifications is turned off"),
    "quiet": ("desktop", "Screen and notifications is turned off"),
    "wifi": ("radios", "Wi-Fi and Bluetooth is turned off"),
    "bluetooth": ("radios", "Wi-Fi and Bluetooth is turned off"),
    "screenshot": ("desktop", "Screen and notifications is turned off"),
    "lock": ("desktop", "Screen and notifications is turned off"),
    "time": ("answers", "Time, battery, timers, sums and computer status is turned off"),
    "date": ("answers", "Time, battery, timers, sums and computer status is turned off"),
    "battery": ("answers", "Time, battery, timers, sums and computer status is turned off"),
    "disk": ("answers", "Time, battery, timers, sums and computer status is turned off"),
    "memory": ("answers", "Time, battery, timers, sums and computer status is turned off"),
    "computer": ("answers", "Time, battery, timers, sums and computer status is turned off"),
    "start": ("answers", "Time, battery, timers, sums and computer status is turned off"),
    "cancel": ("answers", "Time, battery, timers, sums and computer status is turned off"),
    "left": ("answers", "Time, battery, timers, sums and computer status is turned off"),
}


@pytest.mark.parametrize("said,call,answer", ACTIONS)
def test_the_system_commands(said, call, answer):
    fakes = Fakes()
    rig = command([f"Sarah {said}"], actions=fakes.actions)
    assert fakes.calls == [call] and rig.launched == [] and len(rig.said) == 1 and rig.flushes == 1
    assert rig.opened == ([] if answer else rig.said)  # an answer's popup is always shown
    failed = command([f"Sarah {said}"], actions=Fakes(ok=False).actions)
    assert failed.said == rig.said and failed.opened == []


@pytest.mark.parametrize("said,call,answer", ACTIONS)
def test_the_system_commands_switched_off(said, call, answer):
    key, reply = OFF[call[0]]
    fakes = Fakes()
    rig = command([f"Sarah {said}"], actions=fakes.actions, config=Config(tasks={key: False}))
    assert rig.said == [reply] and rig.opened == [] and fakes.calls == []


def test_muting_is_done_before_it_is_announced():
    order = []
    fakes = Fakes()
    fakes.calls = order
    rig = Rig(["Sarah mute"], actions=fakes.actions)
    rig.assistant._feedback.opened = lambda message: order.append(("said", message))
    rig.feed(WAKE, *[TALK] * 5, *[QUIET] * 10)
    assert order == [("volume", "mute", None), ("said", "Volume 40 percent")]


@pytest.mark.parametrize(
    "said,folder,reply",
    [
        ("open Downloads", "Downloads", "Opening Downloads"),
        ("open the downloads folder", "Downloads", "Opening Downloads"),
        ("open my Documents", "Documents", "Opening Documents"),
        ("open Home folder", "Home", "Opening Home"),
        ("open Music folder please", "Music", "Opening Music"),
    ],
)
def test_opens_a_folder(said, folder, reply):
    fakes = Fakes()
    rig = command([f"Sarah {said}"], actions=fakes.actions)
    assert fakes.calls == [("open_folder", folder)] and rig.said == rig.opened == [reply] and rig.launched == []


MUSIC = App("org.gnome.Music.desktop", "Music")
YOUTUBE = App("youtube.desktop", "YouTube Music")


def test_an_app_with_exactly_that_name_wins_over_the_folder():
    fakes = Fakes()
    rig = command(["Sarah open music"], actions=fakes.actions, apps={"music": MUSIC})
    assert rig.launched == [MUSIC] and fakes.calls == []
    rig = command(["Sarah open music folder"], actions=fakes.actions, apps={"music": MUSIC})
    assert rig.launched == [] and fakes.calls == [("open_folder", "Music")]


def test_so_does_a_nickname():
    fakes = Fakes()
    rig = command(
        ["Sarah open music"], actions=fakes.actions, apps={"music": YOUTUBE},
        config=Config(aliases={"Music": YOUTUBE.id}),
    )
    assert rig.launched == [YOUTUBE] and fakes.calls == []


SPOTIFY = App("spotify.desktop", "Spotify")


@pytest.mark.parametrize("said", ["open my music", "open the my music please"])
def test_a_nickname_with_exactly_the_words_said_wins_over_the_folder(said):
    fakes = Fakes()
    rig = command(
        [f"Sarah {said}"], actions=fakes.actions, apps={"my music": SPOTIFY},
        config=Config(aliases={"my music": SPOTIFY.id}),
    )
    assert rig.launched == [SPOTIFY] and fakes.calls == []


def test_so_does_an_app_of_exactly_those_words():
    fakes = Fakes()
    mine = App("my.music.desktop", "My Music")
    rig = command(["Sarah open my music"], actions=fakes.actions, apps={"my music": mine})
    assert rig.launched == [mine] and fakes.calls == []


def test_without_my_the_nickname_with_my_leaves_the_folder():
    fakes = Fakes()
    command(["Sarah open music"], actions=fakes.actions, config=Config(aliases={"my music": SPOTIFY.id}))
    assert fakes.calls == [("open_folder", "Music")]


@pytest.mark.parametrize("apps,config", [
    ({"music": MUSIC}, Config()),
    ({"music": SPOTIFY}, Config(aliases={"music": SPOTIFY.id})),
])
def test_my_does_not_hide_an_app_or_nickname_from_being_found(apps, config):
    rig = command(["Sarah open my music"], actions=Fakes().actions, apps=apps, config=config)
    assert rig.launched == [apps["music"]] and rig.said == [f"Opening {apps['music'].name}"]


def test_the_folder_wins_over_an_app_with_only_part_of_the_name():
    fakes = Fakes()
    rig = command(["Sarah open music"], actions=fakes.actions, apps={"music": YOUTUBE})
    assert rig.launched == [] and fakes.calls == [("open_folder", "Music")]


def test_a_missing_folder():
    fakes = Fakes(folders=())
    assert command(["Sarah open Downloads folder"], actions=fakes.actions).said == ["I couldn't find downloads"]
    assert command(["Sarah open Downloads"], actions=fakes.actions).said == ["I couldn't find downloads"]
    rig = command(["Sarah open music"], actions=fakes.actions, apps={"music": YOUTUBE})
    assert rig.launched == [YOUTUBE]  # as before there were folder commands
    assert fakes.calls == []


def test_a_folder_that_will_not_open():
    rig = command(["Sarah open Downloads"], actions=Fakes(opens=False).actions)
    assert rig.said == ["I couldn't open Downloads"] and rig.opened == []


@pytest.mark.parametrize("said", ["open Downloads on second workspace", "open folder color switcher", "open shared folder"])
def test_other_things_are_still_opened_as_apps(said):
    fakes, windows = Fakes(), Windows()
    rig = command([f"Sarah {said}"], actions=fakes.actions, windows=windows)
    assert fakes.calls == [] and rig.said[0].startswith("I couldn't find ")


def test_folders_need_open_apps_on():
    fakes = Fakes()
    rig = command(["Sarah open Downloads"], actions=fakes.actions, config=Config(tasks={"open_apps": False}))
    assert rig.said == ["Opening apps is turned off"] and fakes.calls == []


SECOND = 13  # frames: just over a second of audio


def test_an_ended_timer_is_said_with_a_sound(tmp_path):
    now = [1000.0]
    timers = Timers(tmp_path / "timers.json", lambda: now[0])
    rig = command(["Sarah set a timer for 10 minutes"], actions=Fakes(timers=timers).actions)
    assert rig.said == ["Timer set for 10 minutes"]
    rig.feed(*[QUIET] * SECOND * 3)
    assert rig.chimes == 0 and len(rig.said) == 1
    now[0] += 600
    order = []
    rig.assistant._feedback.say = lambda message: order.append(message)
    rig.assistant._feedback.chime = lambda: order.append("chime")
    rig.assistant._flush = lambda: order.append("flush")
    rig.feed(*[QUIET] * SECOND)
    assert order == ["chime", "Your 10 minute timer is done", "flush"]
    rig.feed(*[QUIET] * SECOND * 3)
    assert len(order) == 3 and rig.assistant.state == "idle"


def test_timers_are_looked_at_about_once_a_second(tmp_path):
    looked = []

    class Counting(Timers):
        def due(self):
            looked.append(1)
            return []

    Rig([], actions=Fakes(timers=Counting(tmp_path / "timers.json")).actions).feed(*[QUIET] * SECOND * 10)
    assert 9 <= len(looked) <= 11


def test_an_ended_timer_waits_while_a_command_is_being_taken(tmp_path):
    now = [1000.0]
    timers = Timers(tmp_path / "timers.json", lambda: now[0])
    timers.start(5)
    rig = Rig(["Sarah open Claude"], actions=Fakes(timers=timers).actions).feed(WAKE)
    now[0] += 10
    rig.feed(*[TALK] * SECOND * 2)
    assert rig.chimes == 0 and rig.said == []
    rig.feed(*[QUIET] * 10)
    assert rig.said == ["Opening Claude"]
    rig.feed(*[QUIET] * SECOND)
    assert rig.chimes == 1 and rig.said == ["Opening Claude", "Your 5 second timer is done"]


def test_a_timer_that_ended_while_sarah_was_off_is_announced_when_she_starts(tmp_path):
    now = [1000.0]
    Timers(tmp_path / "timers.json", lambda: now[0]).start(60)
    now[0] += 5000
    timers = Timers(tmp_path / "timers.json", lambda: now[0])
    rig = Rig([], actions=Fakes(timers=timers).actions).feed(*[QUIET] * SECOND)
    assert rig.chimes == 1 and rig.said == ["Your 1 minute timer is done"] and rig.flushes == 1
    assert rig.resets == 1  # nothing SARAH said is left to wake her


def test_a_timer_is_announced_even_with_the_switch_off(tmp_path):
    now = [1000.0]
    timers = Timers(tmp_path / "timers.json", lambda: now[0])
    timers.start(1)
    now[0] += 2
    rig = Rig([], config=Config(tasks={"answers": False}), actions=Fakes(timers=timers).actions)
    assert rig.feed(*[QUIET] * SECOND).said == ["Your 1 second timer is done"]


def test_reports_nothing_that_was_heard_in_the_new_commands():
    rig = command(["Sarah go to the secretplace"], windows=Windows())
    assert "secretplace" not in " ".join(rig.events)


def taught(said, corrections=None, **options):
    config = Config(corrections=corrections or {"mix song": "next song"}, **options.pop("settings", {}))
    return command([said], config=config, **options)


@pytest.mark.parametrize(
    "said", ["Hey Sarah, mix song.", "Sarah mix song please", "so, Sarah: MIX SONG", "Sarah can you mix song for me"],
)
def test_a_correction_is_carried_out(said):
    fakes = Fakes()
    rig = taught(said, actions=fakes.actions)
    assert fakes.calls == [("media", "next")] and rig.popups == [] and rig.teachable == []


@pytest.mark.parametrize("corrections", [
    {"Hey Sarah, Mix Song!": "Sarah, next song please"},  # as a hand might write it
    {"MIX SONG": "pause", "mix song": "next song"},  # the later of two ways of writing one phrase
    {"mix song": "next song", "Mix song.": "close Claude"},  # one that may not be used hides no other
])
def test_a_hand_written_correction_is_compared_as_speech_is(corrections):
    fakes = Fakes()
    taught("Sarah mix song", corrections, actions=fakes.actions)
    assert fakes.calls == [("media", "next")]


@pytest.mark.parametrize("said,popups", [
    ("Sarah mix songs", ["Heard: Sarah mix songs"]),
    ("Sarah mix song now", ["Heard: Sarah mix song now"]),  # the whole phrase must match
    ("mix song", []),  # without the name nothing is corrected
])
def test_only_the_whole_phrase_after_the_name_is_corrected(said, popups):
    fakes = Fakes()
    rig = taught(said, actions=fakes.actions)
    assert fakes.calls == [] and rig.popups == popups


def test_a_correction_never_changes_a_command_that_works():
    fakes = Fakes()
    taught("Sarah pause", {"pause": "next song"}, actions=fakes.actions)
    assert fakes.calls == [("media", "pause")]


@pytest.mark.parametrize("corrections", [
    {"mix song": "close Claude"}, {"mix song": "quit Claude"}, {"mix song": "close all Claude windows"},
    {"mix song": "sing"}, {"mix song": ""}, {"mix song": "Hey Sarah"}, {"": "next song"},
    {"mix song": "mix song"}, {"mix song": "song mix", "song mix": "mix song"},
    {"mix song": "song mix", "song mix": "next song"},  # applied once only
])
def test_a_correction_that_may_not_be_used_is_ignored(corrections):
    fakes, windows = Fakes(), Windows()
    rig = taught("Sarah mix song", corrections, actions=fakes.actions, windows=windows)
    assert fakes.calls == [] and windows.calls == [] and rig.launched == []
    assert rig.popups == ["Heard: Sarah mix song"] and rig.teachable == ["Sarah mix song"]


def test_an_empty_correction_does_not_answer_the_name_alone():
    fakes = Fakes()
    rig = Rig(["Hey Sarah", "Hey Sarah"], config=Config(corrections={"": "mute", "hey": "mute"}), actions=fakes.actions)
    rig.feed(WAKE, *[TALK] * 5, *[QUIET] * 10)
    assert rig.assistant.state == "capturing" and fakes.calls == [] and rig.popups == []


def test_a_corrected_command_has_its_switch():
    fakes = Fakes()
    rig = taught("Sarah mix song", actions=fakes.actions, settings={"tasks": {"sound": False}})
    assert fakes.calls == [] and rig.said == ["Volume and media is turned off"]


@pytest.mark.parametrize("meant,said,launched", [
    ("open claude", ["Opening Claude"], [CLAUDE]),
    ("open photoshop", ["I couldn't find photoshop"], []),
])
def test_a_correction_to_open_an_app(meant, said, launched):
    rig = taught("Sarah opn clod", {"opn clod": meant})
    assert rig.said == said and rig.launched == launched


def test_a_correction_to_the_settings_window():
    opened = []
    taught("Sarah show choices", {"show choices": "open Sarah settings"}, open_settings=lambda: opened.append(1) or True)
    assert opened == [1]


def test_go_to_something_that_is_no_app_can_be_corrected():
    windows = Windows()
    rig = taught("Sarah go to fars workspace", {"go to fars workspace": "go to first workspace"}, windows=windows)
    assert windows.calls == [("workspace", 1, 0)] and rig.popups == []
    ignored = taught("Sarah go to the kitchen", {"go to the kitchen": "go to bed room"}, windows=Windows())
    assert ignored.popups == ["Heard: Sarah go to the kitchen"]


def test_using_a_correction_reports_nothing_that_was_heard():
    rig = taught("Sarah mix song", actions=Fakes().actions)
    assert "mix" not in " ".join(rig.events) and "using a correction" in rig.events


def test_what_was_heard_can_be_taught_from_its_popup_but_ignored_speech_cannot():
    assert command(["Sarah mix song"]).teachable == ["Sarah mix song"]
    ignored = command(["mix song"], explain=True)
    assert ignored.popups and ignored.teachable == []
