import json
from dataclasses import replace

import pytest

from sarah.replies import in_language
from sarah.windows import Placer, Shell, Window, WindowsUnavailable


def win(id, app="term.desktop", workspace=0, monitor=0, focused=False, used=0, ready=True, **state):
    return Window(id, app, workspace, monitor, focused, used, ready, **state)


class FakeShell:
    """The extension. `appears` adds a window once the clock passes a time."""

    def __init__(self, *windows, monitors=2, appears=None, draws=None, drops=0, only_primary=False):
        self.windows, self.monitors, self.appears = list(windows), monitors, appears
        self.draws, self.drops, self.only_primary = draws, drops, only_primary
        self.moves, self.now = [], 0.0
        self.acts, self.refuses, self.asks = [], (), ()  # windows that say no, and that ask before closing

    def list(self):
        if self.appears and self.now >= self.appears[0]:
            self.windows.append(self.appears[1])
            self.appears = None
        if self.draws is not None and self.now >= self.draws:
            self.windows = [replace(w, ready=True) for w in self.windows]
        # of two displays, the second is primary
        return list(self.windows), self.monitors, int(self.monitors > 1), self.only_primary

    def move(self, id, workspace, monitor, follow):
        self.moves.append((id, workspace, monitor, follow))
        if self.drops:  # GNOME forgets a move made before the window has settled
            self.drops -= 1
        elif monitor >= 0:
            self.windows = [replace(w, monitor=monitor) if w.id == id else w for w in self.windows]
        return True

    def act(self, id, action):
        self.acts.append((id, action))
        if id in self.refuses:
            return False
        if action == "close" and id not in self.asks:
            self.windows = [w for w in self.windows if w.id != id]
        return True

    def sleep(self, seconds):
        self.now += seconds


class Checked(Placer):
    """Every problem it reports must have a translation."""

    def place_new(self, *args):
        return self._translated(super().place_new(*args))

    def move(self, *args):
        return self._translated(super().move(*args))

    def act(self, *args):
        return self._translated(super().act(*args))

    def _translated(self, problem):
        assert problem is None or in_language("bn", problem) != problem, f"no Bangla for: {problem}"
        return problem


def placer(shell):
    return Checked(shell, sleep=shell.sleep, clock=lambda: shell.now)


def test_waits_for_the_new_window_and_takes_you_there():
    shell = FakeShell(win(1, used=9), appears=(1.0, win(2)))
    p = placer(shell)
    assert p.place_new("term.desktop", "Terminal", p.snapshot(), 2, None) is None
    assert shell.moves == [(2, 1, -1, True)]  # workspace counted from 0 here


@pytest.mark.parametrize("display,index", [("primary", 1), ("secondary", 0)])
def test_displays(display, index):
    shell = FakeShell(appears=(0, win(2)))
    assert placer(shell).place_new("term.desktop", "Terminal", set(), None, display) is None
    assert shell.moves == [(2, -1, index, True)]


def test_an_app_that_makes_no_new_window_has_its_last_used_one_moved():
    shell = FakeShell(win(1, used=5), win(2, used=8), win(3, "other.desktop", used=99))
    assert placer(shell).place_new("term.desktop", "Terminal", {1, 2, 3}, 2, None) is None
    assert shell.moves == [(2, 1, -1, True)] and 3 <= shell.now < 4


def test_waits_longer_for_an_app_that_was_not_open_and_never_moves_another():
    shell = FakeShell(win(3, "other.desktop"))
    problem = placer(shell).place_new("term.desktop", "Terminal", {3}, 2, None)
    assert problem == "I couldn't find the window of Terminal"
    assert shell.moves == [] and shell.now >= 15


def test_no_second_display_is_said_without_waiting():
    shell = FakeShell(monitors=1)
    problem = placer(shell).place_new("term.desktop", "Terminal", set(), None, "secondary")
    assert problem == "There is no second display"
    assert shell.moves == [] and shell.now == 0


def test_no_second_display_still_uses_the_workspace_asked_for():
    shell = FakeShell(win(1), monitors=1)
    assert placer(shell).move("term.desktop", "Terminal", 3, "secondary") == "There is no second display"
    assert shell.moves == [(1, 2, -1, False)]
    shell = FakeShell(monitors=1, appears=(0, win(2)))
    problem = placer(shell).place_new("term.desktop", "Terminal", set(), 3, "secondary")
    assert problem == "There is no second display" and shell.moves == [(2, 2, -1, True)]


def test_primary_display_works_with_one_screen():
    shell = FakeShell(win(1), monitors=1)
    assert placer(shell).move("term.desktop", "Terminal", None, "primary") is None
    assert shell.moves == [(1, -1, 0, False)]


def test_move_takes_the_last_used_window_and_leaves_you_where_you_are():
    shell = FakeShell(win(1, used=8), win(2, used=5))
    assert placer(shell).move("term.desktop", "Terminal", 3, None) is None
    assert shell.moves == [(1, 2, -1, False)]


def test_move_this_window_takes_the_focused_one():
    shell = FakeShell(win(1, used=8), win(2, "other.desktop", focused=True))
    assert placer(shell).move(None, "this window", 2, None) is None
    assert shell.moves == [(2, 1, -1, False)]


@pytest.mark.parametrize(
    "app_id,message", [("term.desktop", "Terminal isn't open"), (None, "There is no window to move")]
)
def test_nothing_to_move(app_id, message):
    shell = FakeShell(win(1, "other.desktop"))
    assert placer(shell).move(app_id, "Terminal", 2, None) == message
    assert shell.moves == []


def test_a_window_that_has_closed_is_said():
    shell = FakeShell(win(1))
    shell.move = lambda *args: False
    assert placer(shell).move("term.desktop", "Terminal", 2, None) == "I couldn't move Terminal"


def test_shell_reads_the_extension_and_asks_it_to_move():
    calls = []

    def call(method, signature, args):
        calls.append((method, signature, args))
        if method == "Move":
            return (True,)
        window = {"id": 7, "app": "a.desktop", "workspace": 1, "monitor": 0, "focused": True, "used": 4}
        window["ready"] = True
        return (json.dumps({"monitors": 2, "primary": 1, "only_primary": False, "windows": [window]}),)

    shell = Shell(call)
    assert shell.list() == ([Window(7, "a.desktop", 1, 0, True, 4, True, None, None)], 2, 1, False)
    assert shell.move(7, 2, -1, False) is True
    assert calls == [("List", "()", ()), ("Move", "(tiib)", (7, 2, -1, False))]


@pytest.mark.parametrize("reply", [("not json",), ('{"windows": 3}',)])
def test_a_reply_that_makes_no_sense_counts_as_unavailable(reply):
    with pytest.raises(WindowsUnavailable):
        Shell(lambda *args: reply).list()


def test_waits_until_a_new_window_has_been_drawn():
    shell = FakeShell(win(1, used=9), appears=(0.4, win(2, ready=False)), draws=5.0)
    p = placer(shell)
    assert p.place_new("term.desktop", "Terminal", {1}, None, "secondary") is None
    assert shell.moves == [(2, -1, 0, True)] and shell.now >= 5  # never the old window


def test_moves_again_when_the_move_did_not_hold():
    shell = FakeShell(win(1, monitor=1), drops=2)
    assert placer(shell).move("term.desktop", "Terminal", None, "secondary") is None
    assert len(shell.moves) == 3 and shell.windows[0].monitor == 0


def test_says_when_the_window_will_not_move():
    shell = FakeShell(win(1, monitor=1), drops=100)
    assert placer(shell).move("term.desktop", "Terminal", None, "secondary") == "I couldn't move Terminal"
    assert len(shell.moves) < 10


@pytest.mark.parametrize("window_on,display", [(0, None), (1, "secondary")])
def test_a_second_display_without_workspaces_is_said(window_on, display):
    shell = FakeShell(win(1, monitor=window_on), only_primary=True)
    problem = placer(shell).move("term.desktop", "Terminal", 2, display)
    assert problem == "Only your primary display has workspaces"
    assert all(workspace == -1 for _, workspace, _, _ in shell.moves)
    assert shell.windows[0].monitor == 0


def test_workspaces_on_the_primary_display_still_work_with_that_setting():
    shell = FakeShell(win(1, monitor=1), only_primary=True)
    assert placer(shell).move("term.desktop", "Terminal", 2, None) is None
    assert shell.moves == [(1, 1, -1, False)]


def test_move_prefers_the_window_in_front_of_you():
    shell = FakeShell(win(1, used=5, focused=True), win(2, used=50))
    placer(shell).move("term.desktop", "Terminal", 2, None)
    assert shell.moves[0][0] == 1


def test_shell_acts_and_reads_the_state_of_windows():
    asked = []

    def call(method, signature, args):
        asked.append((method, signature, args))
        if method == "Act":
            return (True,)
        window = {"id": 7, "app": "a.desktop", "workspace": 1, "monitor": 0, "focused": True, "used": 4, "ready": True}
        full = window | {"id": 8, "minimized": True, "maximized": True}
        return (json.dumps({"monitors": 1, "primary": 0, "only_primary": False, "windows": [window, full]}),)

    shell = Shell(call)
    assert shell.act(7, "close") is True and asked == [("Act", "(ts)", (7, "close"))]
    older, newer = shell.list()[0]  # an extension from before this feature does not send the state
    assert (older.minimized, newer.minimized, newer.maximized) == (None, True, True)


@pytest.mark.parametrize("action", ["close", "minimize", "maximize"])
def test_acts_on_the_last_used_window_of_that_app_only(action):
    shell = FakeShell(win(1, used=5), win(2, used=8), win(3, "other.desktop", used=99, focused=True))
    assert placer(shell).act(action, "term.desktop", "Terminal", False) is None
    assert shell.acts == [(2, action)]


def test_acts_on_every_window_of_that_app_when_asked():
    shell = FakeShell(win(1), win(2), win(3, "other.desktop", focused=True))
    assert placer(shell).act("close", "term.desktop", "Terminal", True) is None
    assert sorted(shell.acts) == [(1, "close"), (2, "close")] and [w.id for w in shell.windows] == [3]


@pytest.mark.parametrize("action", ["close", "minimize", "maximize"])
def test_acts_on_the_window_in_use(action):
    shell = FakeShell(win(1, used=99), win(2, "other.desktop", focused=True))
    assert placer(shell).act(action, None, "this window", False) is None
    assert shell.acts == [(2, action)]


@pytest.mark.parametrize("action", ["close", "minimize", "maximize", "restore"])
def test_nothing_to_act_on(action):
    shell = FakeShell(win(1, "other.desktop"))
    assert placer(shell).act(action, "term.desktop", "Terminal", False) == "Terminal isn't open"
    assert placer(shell).act(action, None, "this window", False) == f"There is no window to {action}"
    assert shell.acts == []


def test_minimize_passes_over_windows_already_minimized():
    shell = FakeShell(win(1, used=1), win(2, used=9, minimized=True))
    assert placer(shell).act("minimize", "term.desktop", "Terminal", False) is None
    assert shell.acts == [(1, "minimize")]


@pytest.mark.parametrize(
    "action,state,said",
    [
        ("minimize", {"minimized": True}, "Terminal is already minimized"),
        ("maximize", {"maximized": True}, "Terminal is already maximized"),
        ("restore", {}, "Terminal is not minimized or maximized"),
    ],
)
def test_says_when_there_is_nothing_to_change(action, state, said):
    shell = FakeShell(win(1, **state))
    assert placer(shell).act(action, "term.desktop", "Terminal", False) == said
    assert shell.acts == []


def test_maximize_brings_back_a_minimized_window():
    shell = FakeShell(win(1, minimized=True, maximized=True))
    assert placer(shell).act("maximize", "term.desktop", "Terminal", False) is None
    assert shell.acts == [(1, "maximize")]


def test_restore_prefers_a_minimized_window():
    shell = FakeShell(win(1, minimized=True, used=1), win(2, maximized=True, used=9, focused=True))
    assert placer(shell).act("restore", "term.desktop", "Terminal", False) is None
    assert shell.acts == [(1, "restore")]


def test_restore_this_window():
    in_front, away = win(1, maximized=True, focused=True), win(2, "other.desktop", minimized=True, used=9)
    shell = FakeShell(in_front, away)
    placer(shell).act("restore", None, "this window", False)
    assert shell.acts == [(1, "restore")]
    # not one minimized long ago, unless nothing is in front
    shell = FakeShell(replace(in_front, maximized=False), away)
    assert placer(shell).act("restore", None, "this window", False) == "This window is not minimized or maximized"
    shell = FakeShell(away)
    assert placer(shell).act("restore", None, "this window", False) is None and shell.acts == [(2, "restore")]


@pytest.mark.parametrize("app_id", [None, "term.desktop"])
def test_restore_it_brings_back_what_was_just_minimized(app_id):
    shell = FakeShell(win(1, focused=True), win(2, "other.desktop", maximized=True))
    p = placer(shell)
    p.act("minimize", app_id, "Terminal", False)
    # the maximized window behind is in front now
    shell.windows = [win(1, minimized=True), win(2, "other.desktop", maximized=True, focused=True)]
    p.act("restore", None, "this window", False)
    assert shell.acts[-1] == (1, "restore")


@pytest.mark.parametrize("since", ["a while", "another command"])
def test_later_on_restore_it_means_the_window_in_front(since):
    shell = FakeShell(win(1, focused=True), win(2, "other.desktop"))
    p = placer(shell)
    p.act("minimize", None, "this window", False)
    shell.windows = [win(1, minimized=True), win(2, "other.desktop", focused=True)]
    if since == "a while":
        shell.sleep(120)
    else:
        p.act("maximize", None, "this window", False)
    shell.windows = [win(1, minimized=True), win(2, "other.desktop", maximized=True, focused=True)]
    p.act("restore", None, "this window", False)
    assert shell.acts[-1] == (2, "restore")


@pytest.mark.parametrize("action", ["close", "minimize", "maximize", "restore"])
def test_an_older_extension_is_told_apart(action):
    shell = FakeShell(win(1, minimized=None, maximized=None))
    with pytest.raises(WindowsUnavailable):
        placer(shell).act(action, "term.desktop", "Terminal", False)
    assert placer(shell).move("term.desktop", "Terminal", 2, None) is None  # moving still works


def test_says_when_a_window_stays_open_to_ask_something():
    shell = FakeShell(win(1), win(2))
    shell.asks = (2,)
    problem = placer(shell).act("close", "term.desktop", "Terminal", True)
    assert problem == "Terminal is still open. It may be asking you something"
    assert 3 <= shell.now < 4 and [w.id for w in shell.windows] == [2]


@pytest.mark.parametrize("action", ["close", "minimize", "maximize"])
def test_says_when_a_window_refuses(action):
    shell = FakeShell(win(1))
    shell.refuses = shell.asks = (1,)
    assert placer(shell).act(action, "term.desktop", "Terminal", False) == f"I couldn't {action} Terminal"
