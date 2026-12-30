"""The time, the date and the battery."""

from datetime import datetime

from sarah.outcome import Outcome, dbus_call

# not from the locale: replies are English until sarah/replies.py translates them
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
MONTHS = "January February March April May June July August September October November December".split()

UPOWER = "org.freedesktop.UPower"
# UPower's one summary of all the computer's batteries
DISPLAY_DEVICE = "/org/freedesktop/UPower/devices/DisplayDevice"
BATTERY, CHARGING = 2, 1
NO_BATTERY = Outcome(False, "This computer has no battery")


def time_now(clock=datetime.now) -> Outcome:
    now = clock()
    return Outcome(True, f"It's {now.hour % 12 or 12}:{now.minute:02} {'AM' if now.hour < 12 else 'PM'}")


def date_today(clock=datetime.now) -> Outcome:
    today = clock()
    return Outcome(True, f"It's {DAYS[today.weekday()]}, {today.day} {MONTHS[today.month - 1]}")


def device(call=dbus_call, **limit) -> dict:
    """What UPower knows about the batteries, taken together. Raises on any failure."""
    return call(
        UPOWER, DISPLAY_DEVICE, "org.freedesktop.DBus.Properties", "GetAll", "(s)",
        (f"{UPOWER}.Device",), system=True, **limit,
    )[0]


def battery(call=dbus_call) -> Outcome:
    try:
        found = device(call)
        if not found["IsPresent"] or found["Type"] != BATTERY:
            return NO_BATTERY
        charging = " and charging" if found["State"] == CHARGING else ""
        return Outcome(True, f"The battery is at {round(found['Percentage'])} percent{charging}")
    except Exception:  # no UPower, or an answer without these
        return Outcome(False, "I couldn't read the battery")
