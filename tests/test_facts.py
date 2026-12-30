from datetime import datetime

import pytest

from sarah import facts
from sarah.outcome import Outcome


@pytest.mark.parametrize(
    "hour, minute, said",
    [(15, 45, "3:45 PM"), (0, 0, "12:00 AM"), (12, 5, "12:05 PM"), (9, 9, "9:09 AM"), (23, 59, "11:59 PM")],
)
def test_time(hour, minute, said):
    clock = lambda: datetime(2026, 12, 30, hour, minute)

    assert facts.time_now(clock) == Outcome(True, f"It's {said}")


@pytest.mark.parametrize(
    "day, said",
    [(datetime(2026, 12, 30), "Wednesday, 30 December"), (datetime(2027, 1, 3), "Sunday, 3 January"),
     (datetime(2027, 5, 31), "Monday, 31 May")],
)
def test_date(day, said):
    assert facts.date_today(lambda: day) == Outcome(True, f"It's {said}")


def test_names_do_not_come_from_the_locale():
    assert len(facts.DAYS) == 7 and len(facts.MONTHS) == 12


def upower(**values):
    values = {"IsPresent": True, "Type": 2, "Percentage": 34.0, "State": 2} | values

    def call(name, path, interface, method, signature="()", args=(), **kwargs):
        assert (name, method) == ("org.freedesktop.UPower", "GetAll") and kwargs["system"] is True
        assert path == "/org/freedesktop/UPower/devices/DisplayDevice"
        return (values,)

    return call


@pytest.mark.parametrize(
    "values, reply",
    [({}, "The battery is at 34 percent"),
     ({"State": 1}, "The battery is at 34 percent and charging"),
     ({"State": 4, "Percentage": 100.0}, "The battery is at 100 percent"),
     ({"State": 5, "Percentage": 79.6}, "The battery is at 80 percent")],
)
def test_battery(values, reply):
    assert facts.battery(upower(**values)) == Outcome(True, reply)


@pytest.mark.parametrize("values", [{"IsPresent": False}, {"Type": 0}, {"Type": 1}])
def test_no_battery(values):
    assert facts.battery(upower(**values)) == Outcome(False, "This computer has no battery")


@pytest.mark.parametrize("call", [lambda *a, **k: ({},), lambda *a, **k: ()])
def test_an_answer_without_what_is_needed(call):
    assert facts.battery(call) == Outcome(False, "I couldn't read the battery")


def test_no_upower():
    def call(*args, **kwargs):
        raise OSError("no bus")

    assert facts.battery(call) == Outcome(False, "I couldn't read the battery")
