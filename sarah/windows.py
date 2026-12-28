"""Move windows between workspaces and displays, through SARAH's GNOME extension.

Only app IDs and positions are read, never window titles.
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
                Window(w["id"], w["app"], w["workspace"], w["monitor"], w["focused"], w["used"], w["ready"])
                for w in data["windows"]
            ]
            return windows, int(data["monitors"]), int(data["primary"]), bool(data["only_primary"])
        except (ValueError, KeyError, TypeError, IndexError) as error:
            raise WindowsUnavailable(str(error)) from error

    def move(self, window_id: int, workspace: int, monitor: int, follow: bool) -> bool:
        """-1 leaves the workspace or display as it is."""
        return bool(self._call("Move", "(tiib)", (window_id, workspace, monitor, follow))[0])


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
