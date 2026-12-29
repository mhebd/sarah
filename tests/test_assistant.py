import numpy as np
import pytest

from sarah.apps import App
from sarah.assistant import NO_EXTENSION, Assistant
from sarah.audio import FRAME
from sarah.config import Config
from sarah.replies import in_language
from sarah.windows import WindowsUnavailable

CLAUDE = App("com.anthropic.Claude.desktop", "Claude")
QUIET = np.zeros(FRAME, dtype=np.int16)
TALK = np.full(FRAME, 100, dtype=np.int16)
WAKE = np.full(FRAME, 7, dtype=np.int16)  # the frame on which the fake detector fires


def translated(message):
    assert in_language("bn", message) != message, f"no Bangla for: {message}"


class Rig:
    def __init__(self, transcripts, launches=True, config=Config(), **options):
        self.transcripts = list(transcripts)
        self.heard, self.launched, self.said, self.popups, self.events = [], [], [], [], []
        self.flushes = self.resets = 0
        self.opened = []  # replies that say an app is opening
        rig = self

        class Wake:
            def process(self, frame, speaking):
                return "hey sarah" if frame[0] == 7 else None

            def reset(self):
                rig.resets += 1

        class Feedback:
            @staticmethod
            def say(message):
                translated(message)
                rig.said.append(message)

            @staticmethod
            def notify(message):
                translated(message)
                rig.popups.append(message)

            @staticmethod
            def opened(message):
                translated(message)
                rig.said.append(message)
                rig.opened.append(message)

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
            return CLAUDE if name == "claude" else None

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
    rig = command(["Hey Sarah what time is it"])
    assert rig.popups == ["Heard: Hey Sarah what time is it"] and rig.said == []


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
