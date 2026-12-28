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

    def list(self) -> tuple[list[Window], int, int]:
        """The windows, the number of displays and which display is primary."""
        reply = self._call("List", "()", ())
        try:
            data = json.loads(reply[0])
            windows = [
                Window(w["id"], w["app"], w["workspace"], w["monitor"], w["focused"], w["used"])
                for w in data["windows"]
            ]
            return windows, int(data["monitors"]), int(data["primary"])
        except (ValueError, KeyError, TypeError, IndexError) as error:
            raise WindowsUnavailable(str(error)) from error

    def move(self, window_id: int, workspace: int, monitor: int, follow: bool) -> bool:
        """-1 leaves the workspace or display as it is."""
        return bool(self._call("Move", "(tiib)", (window_id, workspace, monitor, follow))[0])


def _monitor(display: str | None, monitors: int, primary: int) -> int | None:
    """-1 for no change, None if the display asked for is not there."""
    if display is None:
        return -1
    if display == "primary":
        return primary
    return next((i for i in range(monitors) if i != primary), None)


def _latest(windows: list[Window]) -> Window:
    return max(windows, key=lambda w: (w.last_used, w.id))


class Placer:
    """Each method returns the problem to tell the user, or None if all went well."""

    def __init__(self, shell=None, sleep=time.sleep, clock=time.monotonic):
        self._shell, self._sleep, self._clock = shell or Shell(), sleep, clock

    def snapshot(self) -> set[int]:
        """The windows there are now; take it before opening an app."""
        return {w.id for w in self._shell.list()[0]}

    def _send(self, window: Window, name: str, workspace: int | None, monitor: int, follow: bool) -> str | None:
        index = -1 if workspace is None else workspace - 1
        return None if self._shell.move(window.id, index, monitor, follow) else f"I couldn't move {name}"

    def place_new(self, app_id: str, name: str, before: set[int], workspace: int | None, display: str | None) -> str | None:
        """Wait for the window of an app just opened, move it and go to it."""
        started = self._clock()
        while True:
            windows, monitors, primary = self._shell.list()
            monitor = _monitor(display, monitors, primary)
            if monitor is None:
                return "There is no second display"
            mine = [w for w in windows if w.app_id == app_id]
            new = [w for w in mine if w.id not in before]
            waited = self._clock() - started
            if new or (mine and waited >= REUSE_S):
                return self._send(_latest(new or mine), name, workspace, monitor, True)
            if waited >= NEW_WINDOW_S:
                return f"I couldn't find the window of {name}"
            self._sleep(STEP_S)

    def move(self, app_id: str | None, name: str, workspace: int | None, display: str | None) -> str | None:
        """Move an open window: the app's last used one, or with no app the one in use."""
        windows, monitors, primary = self._shell.list()
        monitor = _monitor(display, monitors, primary)
        if monitor is None:
            return "There is no second display"
        matches = [w for w in windows if (w.focused if app_id is None else w.app_id == app_id)]
        if not matches:
            return "There is no window to move" if app_id is None else f"{name} isn't open"
        return self._send(_latest(matches), name, workspace, monitor, False)
