"""What an everyday action reports back, and the D-Bus and opening calls those actions share."""

import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class Outcome:
    ok: bool
    reply: str  # in English; see sarah/replies.py for the Bangla


def open_uri(uri: str, run=subprocess.run) -> bool:
    """Open a folder or a web address with its default app; False if it could not.

    What that app prints goes nowhere: it can hold addresses, and SARAH's output is logged.
    """
    result = run(
        ["gio", "open", uri], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
    )
    return result.returncode == 0


def dbus_call(
    name: str, path: str, interface: str, method: str, signature: str = "()", args: tuple = (),
    *, system: bool = False, timeout_ms: int = 2000,
) -> tuple:
    """Call a method on the session or system bus. Raises on any failure."""
    from gi.repository import Gio, GLib

    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM if system else Gio.BusType.SESSION)
    return bus.call_sync(
        name, path, interface, method, GLib.Variant(signature, args), None,
        Gio.DBusCallFlags.NONE, timeout_ms, None,
    ).unpack()
