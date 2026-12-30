"""Move, close, resize and switch windows, through SARAH's GNOME extension.

Only app IDs, positions and states are read, never window titles.
"""

import json
import time
from dataclasses import dataclass

BUS_NAME = "org.gnome.Shell"
PATH = "/io/github/mhebd/SarahWindows"
INTERFACE = "io.github.mhebd.SarahWindows"
NEW_WINDOW_S = 15.0  # a slow app, opening for the first time
REUSE_S = 3.0  # an open app that has made no new window by now is not going to
STEP_S = 0.2
JUST_NOW_S = 60.0  # how long "restore it" means the window SARAH last minimized
CLOSE_S = 3.0  # a window still there after this is probably asking about unsaved work
SETTLE_S = 1.5  # an app takes a new size within this, or not at all
SMALL_SHARE = 0.6  # of the work area: a window made small is no wider or taller than this

Rect = tuple[int, int, int, int]  # x, y, width, height


class WindowsUnavailable(Exception):
    """The extension is not there, or did not answer."""


@dataclass(frozen=True)
class Window:
    id: int
    app_id: str
    workspace: int  # counted from 0
    monitor: int
    focused: bool
    last_used: int
    ready: bool = True  # drawn; a move made before that is forgotten
    minimized: bool | None = False  # None: the loaded extension is too old to say
    maximized: bool | None = False  # or full screen
    # not sent by the extension before 0.3.0; only Shell.desk() promises them
    frame: Rect | None = None
    area: Rect | None = None  # of its display, less the panels
    tiled: bool | None = None  # as tall or as wide as the area, but not both
    here: bool | None = None  # on the workspace being looked at


def _call(method: str, signature: str, args: tuple):
    try:
        from gi.repository import Gio, GLib

        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        return bus.call_sync(
            BUS_NAME, PATH, INTERFACE, method, GLib.Variant(signature, args), None,
            Gio.DBusCallFlags.NONE, 2000, None,
        ).unpack()
    except Exception as error:  # ImportError or any D-Bus error
        raise WindowsUnavailable(str(error)) from error


class Shell:
    def __init__(self, call=_call):
        self._call = call

    def _read(self) -> tuple[dict, list[Window]]:
        reply = self._call("List", "()", ())
        try:
            data = json.loads(reply[0])
            windows = [
                Window(w["id"], w["app"], w["workspace"], w["monitor"], w["focused"], w["used"], w["ready"],
                       # an older extension stays loaded until the next login, and sends less
                       w.get("minimized"), w.get("maximized"),
                       tuple(w["frame"]) if "frame" in w else None, tuple(w["area"]) if "area" in w else None,
                       w.get("tiled"), w.get("here"))
                for w in data["windows"]
            ]
        except (ValueError, KeyError, TypeError, IndexError) as error:
            raise WindowsUnavailable(str(error)) from error
        return data, windows

    def desk(self) -> tuple[list[Window], int, int]:
        """The windows, the workspace being looked at (from 0) and how many there are.

        Raises WindowsUnavailable for an extension too old to resize or switch.
        """
        data, windows = self._read()
        try:
            active, count = int(data["active"]), int(data["workspaces"])
        except (ValueError, KeyError, TypeError) as error:
            raise WindowsUnavailable("the loaded extension is from an older version") from error
        if any(w.frame is None or w.area is None for w in windows):
            raise WindowsUnavailable("the loaded extension is from an older version")
        return windows, active, count

    def list(self) -> tuple[list[Window], int, int, bool]:
        """The windows, the number of displays, which is primary, and whether only it has workspaces."""
        data, windows = self._read()
        try:
            return windows, int(data["monitors"]), int(data["primary"]), bool(data["only_primary"])
        except (ValueError, KeyError, TypeError) as error:
            raise WindowsUnavailable(str(error)) from error

    def move(self, window_id: int, workspace: int, monitor: int, follow: bool) -> bool:
        """-1 leaves the workspace or display as it is."""
        return bool(self._call("Move", "(tiib)", (window_id, workspace, monitor, follow))[0])

    def act(self, window_id: int, action: str) -> bool:
        """`action` is close, minimize, maximize, restore, shrink (to its earlier size) or switch.

        False if the window does not allow it.
        """
        return bool(self._call("Act", "(ts)", (window_id, action))[0])

    def place(self, window_id: int, rect: Rect, tile: bool) -> bool:
        """Give the window this position and size. False if it cannot be resized.

        `tile` keeps it the full height, and remembers the size to shrink back to.
        """
        return bool(self._call("Place", "(tiiiib)", (window_id, *rect, tile))[0])

    def go(self, workspace: int) -> bool:
        """Look at that workspace, counted from 0."""
        return bool(self._call("Go", "(i)", (workspace,))[0])


NO_DISPLAY = "There is no second display"
ONLY_PRIMARY = "Only your primary display has workspaces"
TRIES = 5  # moves of one window before giving up


def _monitor(display: str | None, monitors: int, primary: int) -> int | None:
    """-1 for no change, None if the display asked for is not there."""
    if display is None:
        return -1
    if display == "primary":
        return primary
    return next((i for i in range(monitors) if i != primary), None)


def _latest(windows: list[Window]) -> Window:
    # the one in front of you counts first: switching workspaces does not mark a window as used
    return max(windows, key=lambda w: (w.focused, w.last_used, w.id))


def _capital(name: str) -> str:
    return name[:1].upper() + name[1:]


def _visible_first(windows: list[Window]) -> Window:
    return _latest([w for w in windows if not w.minimized] or windows)


def _smaller(frame: Rect, area: Rect) -> Rect | None:
    """Where a window too wide or tall goes, or None if it is small enough."""
    most_wide, most_tall = int(area[2] * SMALL_SHARE), int(area[3] * SMALL_SHARE)
    width, height = min(frame[2], most_wide), min(frame[3], most_tall)
    if (width, height) == frame[2:]:
        return None
    return area[0] + (area[2] - width) // 2, area[1] + (area[3] - height) // 2, width, height


def _half(area: Rect, side: str) -> Rect:
    x, y, width, height = area
    half = width // 2
    return (x, y, half, height) if side == "left" else (x + half, y, width - half, height)


def no_window(name: str) -> str:
    """The reply when the window of an app just opened never came."""
    return f"I couldn't find the window of {name}"


class Placer:
    """Each method returns what to tell the user, or None if all went as asked."""

    def __init__(self, shell=None, sleep=time.sleep, clock=time.monotonic):
        self._shell, self._sleep, self._clock = shell or Shell(), sleep, clock
        self._put_away: tuple[set[int], float] = (set(), 0.0)  # what was last minimized, and when

    def snapshot(self) -> set[int]:
        """The windows there are now; take it before opening an app."""
        return {w.id for w in self._shell.list()[0]}

    def _send(self, window: Window, name: str, workspace: int | None, display: str | None, follow: bool) -> str | None:
        _, monitors, primary, only_primary = self._shell.list()
        monitor, note = _monitor(display, monitors, primary), None
        if monitor is None:
            monitor, note = -1, NO_DISPLAY  # the workspace can still be done
        if workspace is not None and only_primary and (window.monitor if monitor < 0 else monitor) != primary:
            workspace, note = None, ONLY_PRIMARY
        if workspace is None and monitor < 0:
            return note
        index = -1 if workspace is None else workspace - 1
        for _ in range(TRIES):
            if not self._shell.move(window.id, index, monitor, follow):
                break
            if monitor < 0:
                return note
            self._sleep(STEP_S)  # GNOME can put a new window back where it was going to
            if any(w.id == window.id and w.monitor == monitor for w in self._shell.list()[0]):
                return note
        return f"I couldn't move {name}"

    def _nothing_to_do(self, workspace: int | None, display: str | None) -> bool:
        _, monitors, primary, _ = self._shell.list()
        return workspace is None and _monitor(display, monitors, primary) is None

    def place_new(
        self, app_id: str, name: str, before: set[int], workspace: int | None, display: str | None,
        wait: float = NEW_WINDOW_S,
    ) -> str | None:
        """Wait up to `wait` seconds for the window of an app just opened, move it and go to it."""
        if self._nothing_to_do(workspace, display):
            return NO_DISPLAY
        started = self._clock()
        while True:
            mine = [w for w in self._shell.list()[0] if w.app_id == app_id]
            new = [w for w in mine if w.id not in before]
            drawn = [w for w in new if w.ready]
            waited = self._clock() - started
            if drawn:
                return self._send(_latest(drawn), name, workspace, display, True)
            old = [w for w in mine if w.ready]
            if not new and old and waited >= REUSE_S:
                return self._send(_latest(old), name, workspace, display, True)
            if waited >= min(wait, NEW_WINDOW_S):
                return no_window(name)
            self._sleep(STEP_S)

    def move(self, app_id: str | None, name: str, workspace: int | None, display: str | None) -> str | None:
        """Move an open window: the app's last used one, or with no app the one in use."""
        if self._nothing_to_do(workspace, display):
            return NO_DISPLAY
        windows = [w for w in self._shell.list()[0] if w.ready]
        matches = [w for w in windows if (w.focused if app_id is None else w.app_id == app_id)]
        if not matches:
            return "There is no window to move" if app_id is None else f"{name} isn't open"
        return self._send(_latest(matches), name, workspace, display, False)

    def act(self, action: str, app_id: str | None, name: str, every: bool) -> str | None:
        """Close, minimize, maximize, restore or shrink the app's last used window, or every one of them.

        With no app it is the window in use.
        """
        if action == "shrink":
            return self._shrink(app_id, name, every)
        windows = [w for w in self._shell.list()[0] if w.ready]
        if any(w.minimized is None for w in windows):
            raise WindowsUnavailable("the loaded extension is from an older version")
        if app_id is not None:
            mine = [w for w in windows if w.app_id == app_id]
            if not mine:
                return f"{name} isn't open"
        else:
            mine = [w for w in windows if w.focused]
            if action == "restore":
                ids, when = self._put_away
                just_now = [w for w in windows if w.minimized and w.id in ids and self._clock() - when < JUST_NOW_S]
                mine = just_now or mine or [w for w in windows if w.minimized]
            if not mine:
                return f"There is no window to {action}"

        shown = [w for w in mine if not w.minimized]
        hidden = [w for w in mine if w.minimized]
        if action == "minimize":
            fitting, otherwise = shown, "already minimized"
        elif action == "maximize":
            fitting, otherwise = shown or hidden, "already maximized"
        elif action == "restore":
            fitting, otherwise = hidden or [w for w in shown if w.maximized], "not minimized or maximized"
        else:
            fitting, otherwise = mine, ""
        chosen = fitting if every or not fitting else [_latest(fitting)]
        if action == "maximize":
            chosen = [w for w in chosen if w.minimized or not w.maximized]
        if not chosen:
            return f"{_capital(name)} is {otherwise}"

        refused = {w.id for w in chosen if not self._shell.act(w.id, action)}
        # only the command right after a minimize can mean what was minimized
        self._put_away = ({w.id for w in chosen} - refused if action == "minimize" else set()), self._clock()
        if action == "close":
            left = self._wait_until_closed({w.id for w in chosen})
            if left - refused:
                return f"{_capital(name)} is still open. It may be asking you something"
            refused = left  # one that had gone by itself was not a refusal
        return f"I couldn't {action} {name}" if refused else None

    def _wanted(self, app_id: str | None) -> list[Window]:
        """The app's windows, or with no app the one in use. Refuses an extension too old for them."""
        return [w for w in self._shell.desk()[0] if w.ready and (w.focused if app_id is None else w.app_id == app_id)]

    def _forget_minimized(self) -> None:
        self._put_away = set(), 0.0  # another command: "restore it" no longer means what was minimized

    def _settled(self, window_id: int, done) -> Window | None:
        """The window once `done`, or as it is when the wait is over; None if it has gone."""
        started = self._clock()
        while True:
            window = next((w for w in self._shell.desk()[0] if w.id == window_id), None)
            if window is None or done(window) or self._clock() - started >= SETTLE_S:
                return window
            self._sleep(STEP_S)

    def _shrink(self, app_id: str | None, name: str, every: bool) -> str | None:
        mine = self._wanted(app_id)
        if not mine:
            return "There is no window to make small" if app_id is None else f"{name} isn't open"
        shown = [w for w in mine if not w.minimized]
        if not shown:
            return f"{_capital(name)} is minimized"
        chosen = shown if every else [_latest(shown)]
        large = [(w, _smaller(w.frame, w.area)) for w in chosen]
        large = [(w, target) for w, target in large if w.maximized or w.tiled or target]
        if not large:
            return f"{_capital(name)} is already small"
        self._forget_minimized()
        failed = [w for w, target in large if not self._make_small(w, target)]
        return f"I couldn't make {name} small" if failed else None

    def _make_small(self, window: Window, target: Rect | None) -> bool:
        if window.maximized or window.tiled:
            return self._shell.act(window.id, "shrink")  # back to the size it had
        if not self._shell.place(window.id, target, False):
            return False
        if not window.here:
            return True  # an app nobody is drawing takes the size when it is next shown

        def smaller(w: Window) -> bool:
            return w.frame[2] <= target[2] and w.frame[3] <= target[3]

        now = self._settled(window.id, smaller)
        # an app with a smallest size of its own stops short of 60%, which will do
        return now is not None and (now.frame[2] < window.frame[2] or now.frame[3] < window.frame[3])

    def tile(self, app_id: str | None, name: str, side: str) -> str | None:
        """Give the app's last used window, or the one in use, the "left" or "right" half of its display."""
        mine = self._wanted(app_id)
        if not mine:
            return "There is no window to move" if app_id is None else f"{name} isn't open"
        window = _visible_first(mine)
        self._forget_minimized()
        problem = f"I couldn't move {name}"
        if window.minimized or not window.here:
            # it has to be in view: an app nobody is drawing does not take a new size
            if not self._shell.act(window.id, "switch"):
                return problem
            window = self._settled(window.id, lambda w: w.here and not w.minimized)
        was = None  # how it has to be left if the app will not take the half
        if window is not None and (window.maximized or window.tiled):
            # the app has to have its own size back before it can be given another
            was, before = window, window.frame
            if not self._shell.act(window.id, "shrink"):
                return problem
            window = self._settled(window.id, lambda w: not (w.maximized or w.tiled) and w.frame != before)
        if window is None:
            return problem
        before, target = window.frame, _half(window.area, side)
        if self._shell.place(window.id, target, True):
            window = self._settled(window.id, lambda w: w.frame == target)
            if window is None:
                return problem
            if window.frame == target:
                return None
            # an app with a smallest size wider than half is left as it was, not stretched part of the way
            self._shell.act(window.id, "shrink")
            self._shell.place(window.id, before, False)
        if was:
            self._put_back(was, before)
        return problem

    def _put_back(self, was: Window, own: Rect) -> None:
        """Maximize or tile again a window that was; `own` is the size it has otherwise."""
        self._settled(was.id, lambda w: w.frame == own)  # first: this is the size that will be remembered
        if was.maximized:  # or full screen, which comes back as maximized: the extension cannot tell them apart
            self._shell.act(was.id, "maximize")
        else:
            self._shell.place(was.id, was.frame, True)

    def switch(self, app_id: str, name: str) -> str | None:
        """Bring the app's last used window to the front, on whichever workspace. Never opens it."""
        mine = self._wanted(app_id)
        if not mine:
            return f"{name} isn't open"
        self._forget_minimized()
        return None if self._shell.act(_latest(mine).id, "switch") else f"I couldn't switch to {name}"

    def show_desktop(self) -> str | None:
        """Minimize every window on the workspace being looked at."""
        shown = [w for w in self._shell.desk()[0] if w.ready and w.here and not w.minimized]
        done = {w.id for w in shown if self._shell.act(w.id, "minimize")}
        self._put_away = done, self._clock()  # so that "restore it" brings one back
        return None if done else "There is no window to minimize"

    def workspace_there(self, number: int) -> int:
        """The workspace, from 1, that `number` means: past the last means the last, as when moving."""
        return max(min(number, self._shell.desk()[2]), 1)

    def go_to_workspace(self, number: int | None, step: int = 0) -> str | None:
        """Look at workspace `number` (from 1), or with no number the one `step` (1 or -1) along."""
        if number is not None:
            index = self.workspace_there(number) - 1
        else:
            _, active, count = self._shell.desk()
            index = active + step
            if not 0 <= index < count:
                return "There is no other workspace there"
        self._forget_minimized()
        return None if self._shell.go(index) else "I couldn't switch workspaces"

    def _wait_until_closed(self, ids: set[int]) -> set[int]:
        """Those still open after a while."""
        started = self._clock()
        while (left := ids & {w.id for w in self._shell.list()[0]}) and self._clock() - started < CLOSE_S:
            self._sleep(STEP_S)
        return left
