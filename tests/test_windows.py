import json
from dataclasses import replace

import pytest

from sarah.replies import in_language
from sarah.windows import Placer, Shell, Window, WindowsUnavailable


AREA = (0, 32, 1280, 688)  # a display less the top bar
SMALL, LARGE = (100, 100, 400, 300), (10, 40, 1200, 600)


def win(id, app="term.desktop", workspace=0, monitor=0, focused=False, used=0, ready=True, **state):
    state = {"frame": SMALL, "area": AREA, "tiled": False, "here": True} | state
    return Window(id, app, workspace, monitor, focused, used, ready, **state)


class FakeShell:
    """The extension. `appears` adds a window once the clock passes a time."""

    def __init__(self, *windows, monitors=2, appears=None, draws=None, drops=0, only_primary=False,
                 active=0, workspaces=4):
        self.windows, self.monitors, self.appears = list(windows), monitors, appears
        self.draws, self.drops, self.only_primary = draws, drops, only_primary
        self.moves, self.now = [], 0.0
        self.acts, self.refuses, self.asks = [], (), ()  # windows that say no, and that ask before closing
        self.active, self.workspaces, self.places, self.goes = active, workspaces, [], []
        self.stuck = ()  # windows whose app never takes a new size
        self.narrowest = 0  # no window gets narrower than this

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
        elif action == "shrink" and id not in self.stuck:
            self._change(id, maximized=False, tiled=False, frame=SMALL)
        elif action == "maximize":
            self._change(id, maximized=True, frame=AREA)
        elif action == "switch":
            self._change(id, minimized=False, focused=True, here=True)
        return True

    def _change(self, id, **state):
        self.windows = [replace(w, **state) if w.id == id else w for w in self.windows]

    def desk(self):
        return self.list()[0], self.active, self.workspaces

    def place(self, id, rect, tile):
        self.places.append((id, rect, tile))
        if id in self.refuses:
            return False
        if id not in self.stuck:
            self._change(id, frame=(*rect[:2], max(rect[2], self.narrowest), rect[3]), tiled=tile)
        return True

    def go(self, index):
        self.goes.append(index)
        self.active = index
        return True

    def sleep(self, seconds):
        self.now += seconds


class Checked(Placer):
    """Every problem it reports must have a translation."""

    def place_new(self, *args, **kwargs):
        return self._translated(super().place_new(*args, **kwargs))

    def move(self, *args):
        return self._translated(super().move(*args))

    def act(self, *args):
        return self._translated(super().act(*args))

    def tile(self, *args):
        return self._translated(super().tile(*args))

    def switch(self, *args):
        return self._translated(super().switch(*args))

    def show_desktop(self):
        return self._translated(super().show_desktop())

    def go_to_workspace(self, *args, **kwargs):
        return self._translated(super().go_to_workspace(*args, **kwargs))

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


def test_waits_no_longer_than_it_is_told():
    shell = FakeShell(win(1, used=5))
    problem = placer(shell).place_new("term.desktop", "Terminal", {1}, 2, None, wait=2)
    assert problem == "I couldn't find the window of Terminal"
    assert shell.moves == [] and 2 <= shell.now < 2.5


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


def shrink(shell, app_id="term.desktop", name="Terminal", every=False):
    return placer(shell).act("shrink", app_id, name, every)


@pytest.mark.parametrize("state", [{"maximized": True, "frame": AREA}, {"tiled": True, "frame": (0, 32, 640, 688)}])
def test_a_maximized_or_tiled_window_shrinks_to_its_earlier_size(state):
    shell = FakeShell(win(1, **state))
    assert shrink(shell) is None
    assert shell.acts == [(1, "shrink")] and shell.places == []


@pytest.mark.parametrize(
    "frame,target",
    [
        (LARGE, (256, 170, 768, 412)),  # both: 60% of 1280 by 688, in the middle of the work area
        ((0, 32, 1000, 300), (256, 226, 768, 300)),  # only too wide: the height stays
        ((0, 32, 300, 600), (490, 170, 300, 412)),  # only too tall
    ],
)
def test_a_large_plain_window_becomes_at_most_60_percent_and_centred(frame, target):
    shell = FakeShell(win(1, frame=frame))
    assert shrink(shell) is None
    assert shell.places == [(1, target, False)] and shell.acts == []


@pytest.mark.parametrize("frame", [SMALL, (0, 32, 768, 412)])
def test_a_small_window_is_left_alone(frame):
    shell = FakeShell(win(1, frame=frame, focused=True))
    assert shrink(shell) == "Terminal is already small"
    assert shrink(shell, None, "this window") == "This window is already small"
    assert shell.acts == shell.places == []


def test_shrink_does_not_bring_back_a_minimized_window():
    shell = FakeShell(win(1, minimized=True, maximized=True))
    assert shrink(shell) == "Terminal is minimized"
    assert shell.acts == shell.places == []


def test_shrink_takes_a_window_you_can_see_before_a_minimized_one():
    shell = FakeShell(win(1, used=1, frame=LARGE), win(2, used=9, minimized=True))
    assert shrink(shell) is None and [id for id, _, _ in shell.places] == [1]


def test_shrink_every_window_of_an_app():
    shell = FakeShell(win(1, frame=LARGE), win(2, maximized=True), win(3), win(4, "other.desktop", frame=LARGE))
    assert shrink(shell, every=True) is None
    assert shell.acts == [(2, "shrink")] and [id for id, _, _ in shell.places] == [1]


def test_shrink_on_another_workspace_does_not_wait_for_an_app_nobody_is_drawing():
    shell = FakeShell(win(1, frame=LARGE, workspace=2, here=False))
    shell.stuck = (1,)  # it takes the size once it is shown
    assert shrink(shell) is None
    assert len(shell.places) == 1 and shell.acts == [] and shell.now == 0


@pytest.mark.parametrize("app_id,said", [("term.desktop", "Terminal isn't open"),
                                         (None, "There is no window to make small")])
def test_nothing_to_shrink(app_id, said):
    shell = FakeShell(win(1, "other.desktop", frame=LARGE))
    assert shrink(shell, app_id, "Terminal") == said


@pytest.mark.parametrize("how", ["refuses", "stuck"])
def test_a_window_that_will_not_shrink_is_said(how):
    shell = FakeShell(win(1, frame=LARGE))
    setattr(shell, how, (1,))
    assert shrink(shell) == "I couldn't make Terminal small"
    assert shell.now < 3


@pytest.mark.parametrize("side,half", [("left", (0, 32, 640, 688)), ("right", (640, 32, 640, 688))])
def test_tile_takes_exactly_half_of_the_work_area(side, half):
    shell = FakeShell(win(1, used=9), win(2, used=1))
    assert placer(shell).tile("term.desktop", "Terminal", side) is None
    assert shell.places == [(1, half, True)] and shell.acts == []


def test_tile_halves_of_an_odd_width_cover_it_all():
    shell = FakeShell(win(1, area=(1280, 0, 1025, 768), monitor=1))
    placer(shell).tile("term.desktop", "Terminal", "left")
    placer(shell).tile("term.desktop", "Terminal", "right")
    assert [rect for _, rect, _ in shell.places] == [(1280, 0, 512, 768), (1792, 0, 513, 768)]


@pytest.mark.parametrize("state", [{"maximized": True}, {"tiled": True}])
def test_tile_gives_a_maximized_or_tiled_window_its_size_back_first(state):
    shell = FakeShell(win(1, focused=True, frame=AREA, **state))
    assert placer(shell).tile(None, "this window", "right") is None
    assert shell.acts == [(1, "shrink")] and shell.places == [(1, (640, 32, 640, 688), True)]


def test_tile_brings_back_a_minimized_window_first():
    shell = FakeShell(win(1, minimized=True, maximized=True, frame=AREA))
    assert placer(shell).tile("term.desktop", "Terminal", "left") is None
    assert shell.acts == [(1, "switch"), (1, "shrink")] and shell.places == [(1, (0, 32, 640, 688), True)]


def test_tile_goes_to_a_window_on_another_workspace_first():
    # an app nobody is drawing does not take a new size, so it has to be in view
    shell = FakeShell(win(1, workspace=2, here=False))
    assert placer(shell).tile("term.desktop", "Terminal", "left") is None
    assert shell.acts == [(1, "switch")] and shell.places == [(1, (0, 32, 640, 688), True)]


def test_a_window_too_wide_for_half_is_put_back_where_it_was():
    shell = FakeShell(win(1, frame=LARGE))
    shell.narrowest = 900
    assert placer(shell).tile("term.desktop", "Terminal", "left") == "I couldn't move Terminal"
    assert shell.acts == [(1, "shrink")] and shell.places[-1] == (1, LARGE, False)


@pytest.mark.parametrize("app_id,said", [("term.desktop", "Terminal isn't open"), (None, "There is no window to move")])
def test_nothing_to_tile(app_id, said):
    shell = FakeShell(win(1, "other.desktop"))
    assert placer(shell).tile(app_id, "Terminal", "left") == said
    assert shell.places == []


@pytest.mark.parametrize("how", ["refuses", "stuck"])
def test_a_window_that_cannot_be_resized_is_not_tiled(how):
    shell = FakeShell(win(1))
    setattr(shell, how, (1,))
    assert placer(shell).tile("term.desktop", "Terminal", "left") == "I couldn't move Terminal"
    assert shell.now < 3


def test_switch_brings_the_last_used_window_to_the_front():
    shell = FakeShell(win(1, used=5), win(2, used=8, minimized=True, workspace=2), win(3, "other.desktop", used=99))
    assert placer(shell).switch("term.desktop", "Terminal") is None
    assert shell.acts == [(2, "switch")]


def test_switch_never_opens_an_app():
    shell = FakeShell(win(1, "other.desktop"))
    assert placer(shell).switch("term.desktop", "Terminal") == "Terminal isn't open"
    assert shell.acts == []


def test_switch_says_when_the_window_has_gone():
    shell = FakeShell(win(1))
    shell.refuses = (1,)
    assert placer(shell).switch("term.desktop", "Terminal") == "I couldn't switch to Terminal"


def test_show_desktop_minimizes_the_windows_you_are_looking_at_only():
    shell = FakeShell(
        win(1), win(2, "other.desktop"), win(3, minimized=True), win(4, workspace=1, here=False),
        win(5, monitor=1, workspace=1),  # on every workspace, so it is here too
    )
    assert placer(shell).show_desktop() is None
    assert sorted(shell.acts) == [(1, "minimize"), (2, "minimize"), (5, "minimize")]


@pytest.mark.parametrize("windows", [(), (win(1, minimized=True),), (win(1, here=False),)])
def test_show_desktop_with_nothing_to_minimize(windows):
    shell = FakeShell(*windows)
    assert placer(shell).show_desktop() == "There is no window to minimize"
    assert shell.acts == []


def test_show_desktop_leaves_a_window_that_does_not_allow_it():
    shell = FakeShell(win(1), win(2))
    shell.refuses = (1,)
    assert placer(shell).show_desktop() is None
    shell.refuses = (1, 2)
    assert placer(shell).show_desktop() == "There is no window to minimize"


@pytest.mark.parametrize("number,index", [(1, 0), (2, 1), (4, 3), (9, 3)])
def test_go_to_a_workspace_by_number(number, index):
    shell = FakeShell(active=2)
    assert placer(shell).go_to_workspace(number) is None
    assert shell.goes == [index]  # counted from 0 here, and never past the last


@pytest.mark.parametrize("step,index", [(1, 2), (-1, 0)])
def test_go_to_the_next_or_previous_workspace(step, index):
    shell = FakeShell(active=1)
    assert placer(shell).go_to_workspace(None, step) is None
    assert shell.goes == [index]


@pytest.mark.parametrize("active,step", [(0, -1), (3, 1)])
def test_there_is_no_workspace_past_the_ends(active, step):
    shell = FakeShell(active=active)
    assert placer(shell).go_to_workspace(None, step=step) == "There is no other workspace there"
    assert shell.goes == []


def test_says_when_the_workspace_has_gone():
    shell = FakeShell()
    shell.go = lambda index: False
    assert placer(shell).go_to_workspace(2) == "I couldn't switch workspaces"


def test_restore_it_after_show_desktop_brings_back_the_window_you_were_using():
    shell = FakeShell(win(1, used=9), win(2, "other.desktop", used=5), win(3, minimized=True, used=99))
    p = placer(shell)
    p.show_desktop()
    shell.windows = [replace(w, minimized=True) for w in shell.windows]
    assert p.act("restore", None, "this window", False) is None
    assert shell.acts[-1] == (1, "restore")  # not the one minimized before


NEW_ACTIONS = [
    lambda p: p.act("shrink", "other.desktop", "Other", False),
    lambda p: p.tile("other.desktop", "Other", "left"),
    lambda p: p.switch("other.desktop", "Other"),
    lambda p: p.go_to_workspace(2),
]


@pytest.mark.parametrize("new", NEW_ACTIONS, ids=["shrink", "tile", "switch", "workspace"])
def test_after_a_new_command_restore_it_means_the_window_in_front(new):
    shell = FakeShell(win(1, focused=True), win(2, "other.desktop", frame=LARGE))
    p = placer(shell)
    p.act("minimize", None, "this window", False)
    shell.windows = [win(1, minimized=True), win(2, "other.desktop", focused=True, frame=LARGE)]
    assert new(p) is None
    shell.windows = [win(1, minimized=True), win(2, "other.desktop", focused=True, maximized=True)]
    p.act("restore", None, "this window", False)
    assert shell.acts[-1] == (2, "restore")


def test_shell_reads_the_desk_and_asks_for_the_new_things():
    calls = []
    window = {
        "id": 7, "app": "a.desktop", "workspace": 1, "monitor": 0, "focused": True, "used": 4, "ready": True,
        "minimized": False, "maximized": False, "tiled": True, "here": True,
        "frame": [0, 32, 640, 688], "area": [0, 32, 1280, 688],
    }
    reply = {"monitors": 1, "primary": 0, "only_primary": False, "active": 1, "workspaces": 3, "windows": [window]}

    def call(method, signature, args):
        calls.append((method, signature, args))
        return (json.dumps(reply),) if method == "List" else (True,)

    shell = Shell(call)
    windows, active, count = shell.desk()
    assert (active, count) == (1, 3)
    assert (windows[0].frame, windows[0].area, windows[0].tiled, windows[0].here) == (
        (0, 32, 640, 688), (0, 32, 1280, 688), True, True)
    assert shell.place(7, (1, 2, 3, 4), True) is True and shell.go(2) is True
    assert calls[1:] == [("Place", "(tiiiib)", (7, 1, 2, 3, 4, True)), ("Go", "(i)", (2,))]


# what the extension of the version before sends: it stays loaded until the next login
OLD_WINDOW = {"id": 7, "app": "a.desktop", "workspace": 0, "monitor": 0, "focused": True, "used": 4, "ready": True,
              "minimized": False, "maximized": False}


@pytest.mark.parametrize(
    "new",
    [
        lambda p: p.act("shrink", "a.desktop", "A", False),
        lambda p: p.tile("a.desktop", "A", "left"),
        lambda p: p.switch("a.desktop", "A"),
        lambda p: p.show_desktop(),
        lambda p: p.go_to_workspace(2),
        lambda p: p.go_to_workspace(None, 1),
    ],
    ids=["shrink", "tile", "switch", "desktop", "workspace", "next"],
)
@pytest.mark.parametrize("windows", [[OLD_WINDOW], []], ids=["a window", "no windows"])
def test_new_commands_do_nothing_with_an_older_extension(new, windows):
    calls = []

    def call(method, signature, args):
        calls.append(method)
        return (json.dumps({"monitors": 1, "primary": 0, "only_primary": False, "windows": windows}),)

    with pytest.raises(WindowsUnavailable):
        new(Placer(Shell(call)))
    assert set(calls) == {"List"}


@pytest.mark.parametrize("action", ["close", "minimize", "maximize", "restore"])
def test_the_old_commands_still_work_with_the_older_extension(action):
    calls, window = [], OLD_WINDOW | {"minimized": action == "restore"}

    def call(method, signature, args):
        calls.append(method)
        if method != "List":
            return (True,)
        windows = [] if action == "close" and "Act" in calls else [window]
        return (json.dumps({"monitors": 1, "primary": 0, "only_primary": False, "windows": windows}),)

    p = Placer(Shell(call), sleep=lambda s: None)
    assert p.act(action, "a.desktop", "A", False) is None and "Act" in calls
    assert p.move("a.desktop", "A", 2, None) is None or action == "close"


@pytest.mark.parametrize("asked,there", [(1, 1), (3, 3), (4, 4), (9, 4), (0, 1)])
def test_the_workspace_a_number_means(asked, there):
    shell = FakeShell(win(1), workspaces=4)
    assert placer(shell).workspace_there(asked) == there
    assert shell.goes == []


def test_a_maximized_window_too_wide_for_half_is_maximized_again():
    shell = FakeShell(win(1, maximized=True, frame=AREA))
    shell.narrowest = 900
    assert placer(shell).tile("term.desktop", "Terminal", "left") == "I couldn't move Terminal"
    assert shell.windows[0].maximized and shell.windows[0].frame == AREA
    # it was given its own size back first, so restoring it later still works
    assert shell.places[-1] == (1, SMALL, False) and shell.acts[-1] == (1, "maximize")


def test_a_tiled_window_too_wide_for_the_other_half_is_tiled_as_before():
    wide = (380, 32, 900, 688)  # snapped to the right and dragged wider than half
    shell = FakeShell(win(1, tiled=True, frame=wide))
    shell.narrowest = 900
    assert placer(shell).tile("term.desktop", "Terminal", "left") == "I couldn't move Terminal"
    assert shell.windows[0].tiled and shell.windows[0].frame == wide
    assert shell.places[-1] == (1, wide, True)


def test_a_maximized_window_that_refuses_a_new_size_is_maximized_again():
    class Unplaceable(FakeShell):
        def place(self, id, rect, tile):
            super().place(id, rect, tile)
            return False

    shell = Unplaceable(win(1, maximized=True, frame=AREA))
    shell.stuck = ()
    assert placer(shell).tile("term.desktop", "Terminal", "left") == "I couldn't move Terminal"
    assert shell.acts[-1] == (1, "maximize")


def test_tiling_again_waits_for_the_window_to_take_its_own_size():
    """A real app takes a new size a moment later, and tiling remembers the size it finds."""
    wide = (380, 32, 900, 688)

    class Slow(FakeShell):
        later, remembered = None, None

        def place(self, id, rect, tile):
            if tile:
                self.remembered = self.windows[0].frame
            elif rect == SMALL:
                self.places.append((id, rect, tile))
                self.later = (self.now + 0.5, rect)
                return True
            return super().place(id, rect, tile)

        def list(self):
            if self.later and self.now >= self.later[0]:
                self._change(1, frame=self.later[1], tiled=False)
                self.later = None
            return super().list()

        def act(self, id, action):
            if action == "shrink" and self.places:  # the failed half: GNOME's own idea of the size
                self.acts.append((id, action))
                self._change(id, frame=wide, tiled=False)
                return True
            return super().act(id, action)

    shell = Slow(win(1, tiled=True, frame=wide))
    shell.narrowest = 900
    assert placer(shell).tile("term.desktop", "Terminal", "left") == "I couldn't move Terminal"
    assert shell.remembered == SMALL and shell.windows[0].frame == wide
