"""Warning of a low battery: what UPower says, and when to speak of it."""

from collections.abc import Callable

from sarah import facts
from sarah.outcome import dbus_call

LEVELS = (20, 10)  # percent; each is said once
READY_ABOVE = 25  # percent, above which both are said again
WAIT_MS = 500  # SARAH is not listening to anyone meanwhile
DISCHARGING = 2
ON_THE_CHARGER = {facts.CHARGING, 4, 5}  # charging, fully charged and waiting to charge

Reading = tuple[float, int]  # percent, and UPower's state


def read(call=dbus_call) -> Reading | None:
    """UPower's summary of all batteries, or None without one or without an answer in time."""
    try:
        device = facts.device(call, timeout_ms=WAIT_MS)
        if not device["IsPresent"] or device["Type"] != facts.BATTERY:
            return None
        return device["Percentage"], device["State"]
    except Exception:  # no UPower, a slow one, or an answer without these
        return None


class BatteryWarning:
    """Ask `due` now and then: it remembers which levels have been said."""

    def __init__(self, read: Callable[[], Reading | None] = read):
        self._read = read
        self._said: set[int] = set()

    def due(self) -> str | None:
        """The warning to say now, or None."""
        reading = self._read()
        if reading is None:
            return None
        percentage, state = reading
        if not (isinstance(percentage, (int, float)) and 0 <= percentage <= 100):
            return None
        level = round(percentage)  # as it is said
        if state in ON_THE_CHARGER or level > READY_ABOVE:
            self._said.clear()
            return None
        if state != DISCHARGING:
            return None
        reached = {low for low in LEVELS if level <= low}
        if not reached - self._said:
            return None
        self._said |= reached  # fallen past both at once, only this one is said
        return f"The battery is at {level} percent. Plug in the charger"
