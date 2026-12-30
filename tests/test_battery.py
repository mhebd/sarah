"""When SARAH warns that the battery is running low."""

import pytest

from sarah import battery

CHARGING, DISCHARGING, EMPTY, FULL, WAITING_TO_CHARGE, WAITING_TO_DISCHARGE, UNKNOWN = 1, 2, 3, 4, 5, 6, 0


def warning(level):
    return f"The battery is at {level} percent. Plug in the charger"


def over(*readings):
    """What is said at each of these looks: a percentage being used up, or (percentage, state), or None."""
    left = [(reading, DISCHARGING) if isinstance(reading, (int, float)) else reading for reading in readings]
    watch = battery.BatteryWarning(lambda: left.pop(0))
    return [watch.due() for _ in readings]


def test_says_each_level_once():
    assert over(50, 21, 20, 19, 15, 11, 10, 9, 3) == [
        None, None, warning(20), None, None, None, warning(10), None, None]


def test_the_number_is_the_real_one():
    assert over(17) == [warning(17)]
    assert over(20.4) == [warning(20)]
    assert over(20.6) == [None]
    assert over(19.6, 9.6) == [warning(20), warning(10)]


def test_falling_past_both_says_only_the_lower_one():
    assert over(60, 8, 7) == [None, warning(8), None]


def test_low_at_the_start_is_said_once():
    assert over(12, 12, 12) == [warning(12), None, None]
    assert over(0) == [warning(0)]


def test_ready_again_above_25_percent():
    assert over(20, 25, 20) == [warning(20), None, None]
    assert over(20, 26, 20) == [warning(20), None, warning(20)]
    assert over(10, 26, 10) == [warning(10), None, warning(10)]


@pytest.mark.parametrize("state", [CHARGING, FULL, WAITING_TO_CHARGE])
def test_nothing_is_said_on_the_charger_which_readies_both(state):
    assert over((5, state), (15, state)) == [None, None]
    assert over(20, (20, state), 20) == [warning(20), None, warning(20)]
    assert over(8, (9, state), 8) == [warning(8), None, warning(8)]


@pytest.mark.parametrize("state", [UNKNOWN, EMPTY, WAITING_TO_DISCHARGE, 99])
def test_another_state_says_nothing_and_readies_nothing(state):
    assert over((15, state)) == [None]
    assert over(20, (20, state), 20) == [warning(20), None, None]
    # but a level back above 25 percent readies both, whatever the state
    assert over(20, (60, state), 19) == [warning(20), None, warning(19)]


@pytest.mark.parametrize("odd", [None, (float("nan"), DISCHARGING), (-1.0, DISCHARGING), (101.0, DISCHARGING),
                                 ("15", DISCHARGING), (None, DISCHARGING), (float("inf"), CHARGING)])
def test_a_missing_or_odd_reading_is_passed_over(odd):
    assert over(odd) == [None]
    assert over(20, odd, 20) == [warning(20), None, None]


def test_a_reading_that_wobbles_does_not_repeat():
    assert over(21, 20, 21, 20, 19, 21, 20) == [None, warning(20), None, None, None, None, None]
    assert over(20, 26, 24, 26, 24) == [warning(20), None, None, None, None]
    assert over(20, 24, 25, 24, 20) == [warning(20), None, None, None, None]
    assert over(11, 10, 11, 10) == [warning(11), warning(10), None, None]


def upower(**values):
    values = {"IsPresent": True, "Type": 2, "Percentage": 34.5, "State": 2} | values

    def call(name, path, interface, method, signature="()", args=(), **options):
        assert (name, method) == ("org.freedesktop.UPower", "GetAll")
        assert path == "/org/freedesktop/UPower/devices/DisplayDevice"
        # no more than half a second, while SARAH is not listening to anyone
        assert options == {"system": True, "timeout_ms": 500}
        return (values,)

    return call


def test_reads_the_summary_of_all_batteries():
    assert battery.read(upower()) == (34.5, 2)


@pytest.mark.parametrize("values", [{"IsPresent": False}, {"Type": 0}, {"Type": 1}])
def test_no_battery_gives_no_reading(values):
    assert battery.read(upower(**values)) is None


@pytest.mark.parametrize("call", [lambda *a, **k: ({},), lambda *a, **k: ()])
def test_an_answer_without_what_is_needed_gives_no_reading(call):
    assert battery.read(call) is None


def test_no_upower_or_too_slow_gives_no_reading():
    def call(*args, **options):
        raise TimeoutError("half a second passed")

    assert battery.read(call) is None
