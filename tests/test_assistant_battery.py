"""The low battery warning among what SARAH says by herself."""

from dataclasses import replace
from datetime import datetime, timedelta

from sarah.battery import BatteryWarning
from sarah.config import Config
from sarah.reminders import Reminders
from sarah.timers import Timers
from test_assistant import QUIET, TALK, WAKE, Fakes, Rig

SECOND = 13  # frames, a little over a second
LOW = "The battery is at 15 percent. Plug in the charger"


class Battery:
    """Answers each look with `reading`, and counts the looks."""

    def __init__(self, reading=(15.0, 2)):
        self.reading, self.looks = reading, 0

    def __call__(self):
        self.looks += 1
        return self.reading


def rig_with(battery, transcripts=(), config=Config(), **actions):
    now = [100.0]
    fakes = Fakes()
    fakes.actions = replace(fakes.actions, battery_warning=BatteryWarning(battery), **actions)
    rig = Rig(list(transcripts), config=config, actions=fakes.actions, clock=lambda: now[0])
    return rig, now


def order_of(rig):
    """The sound, what is said and the dropping of what was heard meanwhile, in order."""
    order = []
    rig.assistant._feedback.chime = lambda: order.append("chime")
    rig.assistant._feedback.say = lambda message: order.append(message)
    rig.assistant._feedback.remind = lambda messages: order.extend(messages)
    rig.assistant._flush = lambda: order.append("flush")
    return order


def test_a_battery_low_at_the_start_is_warned_of_with_a_sound():
    rig, _ = rig_with(Battery())
    order = order_of(rig)

    rig.feed(*[QUIET] * SECOND)

    assert order == ["chime", LOW, "flush"] and rig.assistant.state == "idle"
    assert rig.events == ["the battery is low"] and rig.resets == 1


def test_it_is_looked_at_once_a_minute():
    battery = Battery((80.0, 2))
    rig, now = rig_with(battery)
    rig.feed(*[QUIET] * SECOND * 5)
    assert battery.looks == 1
    now[0] += 59
    rig.feed(*[QUIET] * SECOND * 5)
    assert battery.looks == 1
    now[0] += 1
    rig.feed(*[QUIET] * SECOND * 5)
    assert battery.looks == 2 and rig.said == [] and rig.chimes == 0 and rig.flushes == 0


def test_the_warning_is_not_repeated_at_the_next_look():
    rig, now = rig_with(Battery())
    for _ in range(3):
        rig.feed(*[QUIET] * SECOND)
        now[0] += 60
    assert rig.said == [LOW] and rig.chimes == 1


def test_it_waits_while_a_command_is_being_taken():
    battery = Battery()
    rig, _ = rig_with(battery, ["Sarah open Claude"])
    rig.feed(WAKE, *[TALK] * SECOND * 3)
    assert battery.looks == 0 and rig.said == []
    rig.feed(*[QUIET] * 10)
    assert rig.said == ["Opening Claude"]
    rig.feed(*[QUIET] * SECOND)
    assert rig.said == ["Opening Claude", LOW]


def test_it_waits_while_a_note_is_being_taken():
    battery = Battery()
    rig, _ = rig_with(battery)
    rig.assistant._await_note()
    rig.feed(*[QUIET] * SECOND * 2)
    assert rig.assistant.state == "dictating" and battery.looks == 0


def test_with_a_timer_and_a_reminder_there_is_one_sound(tmp_path):
    clock = [1000.0]
    timers = Timers(tmp_path / "timers.json", lambda: clock[0])
    timers.start(5)
    when = [datetime(2026, 12, 30, 10, 0)]
    reminders = Reminders(tmp_path / "reminders.json", lambda: when[0])
    reminders.add(reminders.read("remind me in 1 minute to eat"))
    clock[0] += 10
    when[0] += timedelta(minutes=1)
    rig, _ = rig_with(Battery(), timers=timers, reminders=reminders)
    order = order_of(rig)

    rig.feed(*[QUIET] * SECOND)

    assert order == ["chime", "Your 5 second timer is done", LOW, "Reminder: eat", "flush"]


def test_switched_off_nothing_is_looked_at_or_said():
    battery = Battery()
    rig, now = rig_with(battery, config=Config(tasks={"battery_warning": False}))
    for _ in range(3):
        rig.feed(*[QUIET] * SECOND)
        now[0] += 60
    assert battery.looks == 0 and rig.said == [] and rig.chimes == 0


def test_the_battery_commands_switch_does_not_stop_the_warning():
    rig, _ = rig_with(Battery(), config=Config(tasks={"answers": False}))
    assert rig.feed(*[QUIET] * SECOND).said == [LOW]


def test_without_a_battery_nothing_happens():
    rig, _ = rig_with(Battery(None))
    rig.feed(*[QUIET] * SECOND * 3)
    assert rig.said == [] and rig.chimes == 0 and rig.flushes == 0 and rig.resets == 0
