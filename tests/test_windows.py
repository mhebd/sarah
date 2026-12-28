import json

import pytest

from sarah.windows import Placer, Shell, Window, WindowsUnavailable


def win(id, app="term.desktop", workspace=0, monitor=0, focused=False, used=0):
    return Window(id, app, workspace, monitor, focused, used)


class FakeShell:
    """The extension. `appears` adds a window once the clock passes a time."""

    def __init__(self, *windows, monitors=2, appears=None):
        self.windows, self.monitors, self.appears = list(windows), monitors, appears
        self.moves, self.now = [], 0.0

    def list(self):
        if self.appears and self.now >= self.appears[0]:
            self.windows.append(self.appears[1])
            self.appears = None
        return list(self.windows), self.monitors, int(self.monitors > 1)  # of two, the second is primary

    def move(self, id, workspace, monitor, follow):
        self.moves.append((id, workspace, monitor, follow))
        return True

    def sleep(self, seconds):
        self.now += seconds


def placer(shell):
    return Placer(shell, sleep=shell.sleep, clock=lambda: shell.now)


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
    problem = placer(shell).place_new("term.desktop", "Terminal", set(), 2, "secondary")
    assert problem == "There is no second display"
    assert shell.moves == [] and shell.now == 0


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
        return (json.dumps({"monitors": 2, "primary": 1, "windows": [window]}),)

    shell = Shell(call)
    assert shell.list() == ([Window(7, "a.desktop", 1, 0, True, 4)], 2, 1)
    assert shell.move(7, 2, -1, False) is True
    assert calls == [("List", "()", ()), ("Move", "(tiib)", (7, 2, -1, False))]


@pytest.mark.parametrize("reply", [("not json",), ('{"windows": 3}',)])
def test_a_reply_that_makes_no_sense_counts_as_unavailable(reply):
    with pytest.raises(WindowsUnavailable):
        Shell(lambda *args: reply).list()
