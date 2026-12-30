"""What an everyday action reports back, and the D-Bus call those actions share."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Outcome:
    ok: bool
    reply: str  # in English; see sarah/replies.py for the Bangla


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
