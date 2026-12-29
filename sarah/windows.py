"""Move, close and resize windows, through SARAH's GNOME extension.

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
    maximized: bool | None = False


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

    def list(self) -> tuple[list[Window], int, int, bool]:
        """The windows, the number of displays, which is primary, and whether only it has workspaces."""
        reply = self._call("List", "()", ())
        try:
            data = json.loads(reply[0])
            windows = [
                Window(w["id"], w["app"], w["workspace"], w["monitor"], w["focused"], w["used"], w["ready"],
                       # not sent by the extension of 0.2.0, which stays loaded until the next login
                       w.get("minimized"), w.get("maximized"))
                for w in data["windows"]
            ]
            return windows, int(data["monitors"]), int(data["primary"]), bool(data["only_primary"])
        except (ValueError, KeyError, TypeError, IndexError) as error:
            raise WindowsUnavailable(str(error)) from error

    def move(self, window_id: int, workspace: int, monitor: int, follow: bool) -> bool:
        """-1 leaves the workspace or display as it is."""
        return bool(self._call("Move", "(tiib)", (window_id, workspace, monitor, follow))[0])

    def act(self, window_id: int, action: str) -> bool:
        """`action` is close, minimize, maximize or restore. False if the window does not allow it."""
        return bool(self._call("Act", "(ts)", (window_id, action))[0])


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

    def place_new(self, app_id: str, name: str, before: set[int], workspace: int | None, display: str | None) -> str | None:
        """Wait for the window of an app just opened, move it and go to it."""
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
            if waited >= NEW_WINDOW_S:
                return f"I couldn't find the window of {name}"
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
        """Close, minimize, maximize or restore the app's last used window, or every one of them.

        With no app it is the window in use.
        """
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
            return f"{name[:1].upper()}{name[1:]} is {otherwise}"

        refused = {w.id for w in chosen if not self._shell.act(w.id, action)}
        # only the command right after a minimize can mean what was minimized
        self._put_away = ({w.id for w in chosen} - refused if action == "minimize" else set()), self._clock()
        if action == "close":
            left = self._wait_until_closed({w.id for w in chosen})
            if left - refused:
                return f"{name[:1].upper()}{name[1:]} is still open. It may be asking you something"
            refused = left  # one that had gone by itself was not a refusal
        return f"I couldn't {action} {name}" if refused else None

    def _wait_until_closed(self, ids: set[int]) -> set[int]:
        """Those still open after a while."""
        started = self._clock()
        while (left := ids & {w.id for w in self._shell.list()[0]}) and self._clock() - started < CLOSE_S:
            self._sleep(STEP_S)
        return left
