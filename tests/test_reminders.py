import json
import stat
import time
from datetime import datetime, timedelta

import pytest

from sarah import reminders
from sarah.outcome import Outcome
from sarah.reminders import Reminder, Reminders, read_reminder

NOW = datetime(2026, 12, 30, 14, 0)  # a Wednesday

NO_TIME = Outcome(False, "When should I remind you? Say at 5 PM, or in 20 minutes")
NO_TEXT = Outcome(False, "What should I remind you about?")
NOTHING = Outcome(False, "What should I remind you about, and when?")
PAST = Outcome(False, "That time has already passed")
FAR = Outcome(False, "A reminder can be at most a year ahead")
LONG = Outcome(False, "A reminder can be at most 200 characters")
NONE = Outcome(False, "There are no reminders")
REPEATS = Outcome(False, "I can't repeat a reminder yet")


@pytest.fixture
def zone(monkeypatch):
    """Sets the local time zone for one test."""
    def use(name):
        monkeypatch.setenv("TZ", name)
        time.tzset()

    yield use
    monkeypatch.undo()
    time.tzset()


@pytest.fixture(autouse=True)
def utc(zone):
    zone("UTC")


def at(day, hour, minute=0, month=12, year=2026):
    return datetime(year, month, day, hour, minute)


@pytest.mark.parametrize(
    "said, due, text",
    [
        ("remind me at 5 to call Rahim", at(30, 17), "call Rahim"),
        ("Remind me at 5:30 PM to call Rahim.", at(30, 17, 30), "call Rahim"),
        ("remind me to call Rahim at 5", at(30, 17), "call Rahim"),
        ("remind me to call Rahim at 5.30 p.m.", at(30, 17, 30), "call Rahim"),
        ("remind me to call Rahim at five thirty", at(30, 17, 30), "call Rahim"),
        ("remind me to call Rahim at 5 30", at(30, 17, 30), "call Rahim"),
        ("remind me to call Rahim at half past five", at(30, 17, 30), "call Rahim"),
        ("remind me to call Rahim at 17:30", at(30, 17, 30), "call Rahim"),
        ("remind me at 2 to eat", at(31, 14), "eat"),  # it is just 2, so the next time
        ("remind me at 9 to sleep", at(30, 21), "sleep"),
        ("remind me at 12 to sleep", at(31, 12), "sleep"),  # a bare 12 is noon, not midnight
        ("remind me at quarter past 12 to eat", at(31, 12, 15), "eat"),
        ("remind me at 12 AM to sleep", at(31, 0), "sleep"),
        ("remind me at midnight to sleep", at(31, 0), "sleep"),
        ("remind me at noon to eat", at(31, 12), "eat"),
        ("remind me at 12 PM to eat", at(31, 12), "eat"),
        ("remind me at 5 AM to run", at(31, 5), "run"),
        ("remind me tomorrow at 9 to pay rent", at(31, 9), "pay rent"),
        ("remind me tomorrow at 9 AM to pay rent", at(31, 9), "pay rent"),
        ("remind me tomorrow at 5 to pay rent", at(31, 17), "pay rent"),
        ("remind me tomorrow at 12 to pay rent", at(31, 12), "pay rent"),
        ("remind me at 9 tomorrow to pay rent", at(31, 9), "pay rent"),
        ("remind me to pay rent tomorrow at 9", at(31, 9), "pay rent"),
        ("remind me to pay rent at 9 AM tomorrow", at(31, 9), "pay rent"),
        ("remind me tomorrow to pay rent at 9", at(31, 9), "pay rent"),
        ("remind me tomorrow 9 PM to pay rent", at(31, 21), "pay rent"),
        ("remind me tomorrow evening at 8 to pay rent", at(31, 20), "pay rent"),
        ("remind me tomorrow morning at 6 to pay rent", at(31, 6), "pay rent"),
        ("remind me today at 5 to pay rent", at(30, 17), "pay rent"),
        ("remind me tonight at 9 to lock the door", at(30, 21), "lock the door"),
        ("remind me tonight at 12 to lock the door", at(31, 0), "lock the door"),
        ("remind me tonight at 1 to lock the door", at(31, 1), "lock the door"),
        ("remind me today at midnight to lock the door", at(31, 0), "lock the door"),
        ("remind me in the evening at 7 to walk", at(30, 19), "walk"),
        ("remind me to walk at 7 in the evening", at(30, 19), "walk"),
        ("remind me to go to bed at 10 at night", at(30, 22), "go to bed"),
        ("remind me day after tomorrow at 9 to pay rent", at(1, 9, month=1, year=2027), "pay rent"),
        ("remind me in 20 minutes to check the cake", at(30, 14, 20), "check the cake"),
        ("remind me to check the cake in 20 minutes", at(30, 14, 20), "check the cake"),
        ("remind me in an hour to stretch", at(30, 15), "stretch"),
        ("remind me in half an hour to stretch", at(30, 14, 30), "stretch"),
        ("remind me in an hour and a half to stretch", at(30, 15, 30), "stretch"),
        ("remind me in two and a half hours to stretch", at(30, 16, 30), "stretch"),
        ("remind me in 1 hour and 15 minutes to stretch", at(30, 15, 15), "stretch"),
        ("remind me in 90 seconds to stretch", datetime(2026, 12, 30, 14, 1, 30), "stretch"),
        ("remind me in 2 days to pay rent", at(1, 14, month=1, year=2027), "pay rent"),
        ("remind me in 2 days at 9 to pay rent", at(1, 9, month=1, year=2027), "pay rent"),
        ("remind me in a week to pay rent", at(6, 14, month=1, year=2027), "pay rent"),
        ("remind me to look at the 5 reports in 10 minutes", at(30, 14, 10), "look at the 5 reports"),
        ("remind me in 10 minutes to look at the 5 reports", at(30, 14, 10), "look at the 5 reports"),
        ("remind me in 10 minutes to check in 5 minutes", at(30, 14, 10), "check in 5 minutes"),
        ("remind me to meet at the office at 5", at(30, 17), "meet at the office"),
        ("remind me to call at 5 in 10 minutes", at(30, 14, 10), "call at 5"),
        ("remind me at 5 to call Rahim tomorrow", at(30, 17), "call Rahim tomorrow"),
        ("remind me at 5 that I have a meeting", at(30, 17), "I have a meeting"),
        ("remind me about the Friday meeting at 5", at(30, 17), "the Friday meeting"),
        ("remind me at 5 about the meeting", at(30, 17), "the meeting"),
        ("Please remind me to call Rahim, at 5 please.", at(30, 17), "call Rahim"),
        (", can you remind me to call Rahim at 5?", at(30, 17), "call Rahim"),
        ("remind me to email Dr. Khan (HR) at 5.", at(30, 17), "email Dr. Khan (HR)"),
        ("remind me to say please at 5", at(30, 17), "say please"),
        # "after", "later" and "from now"
        ("remind me after 10 minutes to call Rahim", at(30, 14, 10), "call Rahim"),
        ("remind me after an hour to stretch", at(30, 15), "stretch"),
        ("remind me to stretch after an hour", at(30, 15), "stretch"),
        ("remind me to check the oven 10 minutes later", at(30, 14, 10), "check the oven"),
        ("remind me five minutes from now to go", at(30, 14, 5), "go"),
        ("remind me to go five minutes from now.", at(30, 14, 5), "go"),
        ("remind me in 5 minutes from now to go", at(30, 14, 5), "go"),
        # no "at", with AM, PM or a colon
        ("remind me 5 PM to call Rahim", at(30, 17), "call Rahim"),
        ("remind me 17:30 to call Rahim", at(30, 17, 30), "call Rahim"),
        ("remind me tomorrow 9 AM to pay the bill", at(31, 9), "pay the bill"),
        ("remind me to call Rahim 5 PM.", at(30, 17), "call Rahim"),
        ("remind me to call Rahim 5:30", at(30, 17, 30), "call Rahim"),
        ("remind me to call Rahim half past 5 pm", at(30, 17, 30), "call Rahim"),
        ("remind me to pay the bill tomorrow 9 AM", at(31, 9), "pay the bill"),
        ("remind me tomorrow to pay the bill 9 AM", at(31, 9), "pay the bill"),
        ("remind me to eat tomorrow noon", at(31, 12), "eat"),
        # "daily" and "every" inside the text are part of it
        ("remind me to take my daily medicine at 9", at(30, 21), "take my daily medicine"),
        ("remind me at 9 to take my daily medicine", at(30, 21), "take my daily medicine"),
        ("remind me to read the daily at 5", at(30, 17), "read the daily"),
        ("remind me to call every client at 5", at(30, 17), "call every client"),
        # days of the week; 30 December 2026 is a Wednesday
        ("remind me on Friday at 5 to call Rahim", at(1, 17, month=1, year=2027), "call Rahim"),
        ("remind me Friday at 5 PM to call Rahim", at(1, 17, month=1, year=2027), "call Rahim"),
        ("remind me to call Rahim on Friday at 5", at(1, 17, month=1, year=2027), "call Rahim"),
        ("remind me to call Rahim Friday 5 PM", at(1, 17, month=1, year=2027), "call Rahim"),
        ("remind me to call Rahim at 5 on Friday", at(1, 17, month=1, year=2027), "call Rahim"),
        ("remind me at 5 on Friday to call Rahim", at(1, 17, month=1, year=2027), "call Rahim"),
        ("remind me on Friday to call Rahim at 5", at(1, 17, month=1, year=2027), "call Rahim"),
        ("remind me next Friday at 5 to call Rahim", at(1, 17, month=1, year=2027), "call Rahim"),
        ("remind me this Friday at 5 to call Rahim", at(1, 17, month=1, year=2027), "call Rahim"),
        ("remind me to call Rahim on coming Friday at 5", at(1, 17, month=1, year=2027), "call Rahim"),
        ("remind me Monday morning at 9 to go", at(4, 9, month=1, year=2027), "go"),
        ("remind me on Friday evening at 8 to go", at(1, 20, month=1, year=2027), "go"),
        ("remind me on Thursday at 5 to go", at(31, 17), "go"),
        ("remind me on Wednesday at 5 to go", at(30, 17), "go"),  # today, as it is still ahead
        ("remind me on Wednesday at 9 AM to go", at(6, 9, month=1, year=2027), "go"),
        ("remind me on Wednesday at midnight to go", at(31, 0), "go"),
        ("remind me next Wednesday at 5 to go", at(6, 17, month=1, year=2027), "go"),
        ("remind me to prepare for Friday at 5", at(30, 17), "prepare for Friday"),
        ("remind me to ask about last Friday at 5", at(30, 17), "ask about last Friday"),
        ("remind me to shop on Black Friday at 5", at(30, 17), "shop on Black Friday"),
        ("remind me at 5 to call Rahim on Friday", at(30, 17), "call Rahim on Friday"),
        ("remind me, at 5, to call Rahim.", at(30, 17), "call Rahim"),
        ("remind me at 5 and call Rahim", at(30, 17), "call Rahim"),
        ("remind me at 5 on the 2nd floor to meet", at(30, 17), "on the 2nd floor to meet"),
        ("remind me today evening at 6 to walk", at(30, 18), "walk"),
        ("remind me tomorrow at 9 in the morning to walk", at(31, 9), "walk"),
    ],
)
def test_reading_a_reminder(said, due, text):
    assert read_reminder(said, NOW) == Reminder(due, text)


@pytest.mark.parametrize(
    "said, now, due",
    [
        ("at 5", at(30, 17), at(31, 17)),  # just passed
        ("at 5", datetime(2026, 12, 30, 17, 0, 30), at(31, 17)),
        ("at 5", at(30, 3), at(30, 17)),  # never 5 in the morning on a guess
        ("at 6", at(30, 3), at(30, 6)),
        ("at 6", at(30, 7), at(30, 18)),
        ("at 12", at(30, 9), at(30, 12)),
        ("at 12", at(30, 20), at(31, 12)),
        ("at 12", at(30, 0, 30), at(30, 12)),
        ("at 12:30", at(30, 13), at(31, 12, 30)),
        ("tomorrow at 12 AM", at(30, 14), at(31, 0)),
        ("tonight at 2", at(30, 1), at(30, 2)),
    ],
)
def test_the_next_time_it_is_that_hour(said, now, due):
    assert read_reminder(f"remind me {said} to eat", now) == Reminder(due, "eat")


@pytest.mark.parametrize(
    "said",
    [
        "what time is it", "open reminders", "what are my reminders", "cancel my reminders", "",
        "remind", "reminder me at 5", "I said remind me at 5",
    ],
)
def test_what_is_no_reminder(said):
    assert read_reminder(said, NOW) is None


@pytest.mark.parametrize(
    "said, problem",
    [
        ("remind me to call Rahim", NO_TIME),
        ("remind me to call Rahim tomorrow", NO_TIME),
        ("remind me tomorrow morning to water the plants", NO_TIME),
        ("remind me to buy 2 eggs today", NO_TIME),
        ("remind me to turn it off in 5", NO_TIME),
        ("remind me at 25 to call", NO_TIME),
        ("remind me in 0 minutes to call", NO_TIME),
        ("remind me in 2 months to call", NO_TIME),
        ("remind me to call next week at 5", NO_TIME),  # a day SARAH cannot read is not guessed at
        ("remind me next week Friday at 5 to call", NO_TIME),
        ("remind me Friday next week to call at 5", NO_TIME),
        ("remind me on Friday 5 January at 5 to call", NO_TIME),
        ("remind me on Friday 5 January to call at 5", NO_TIME),
        ("remind me on Friday to call", NO_TIME),
        ("remind me to buy 5 eggs", NO_TIME),
        ("remind me to pay 5.30", NO_TIME),
        ("remind me after 5 to call", NO_TIME),
        ("remind me tomorrow 20 people are coming", NO_TIME),
        # without "at", a time after "to", "for" and the like belongs to the text
        ("remind me to move the meeting to 5 PM", NO_TIME),
        ("remind me to set the alarm for 6 AM", NO_TIME),
        ("remind me to move the meeting to tomorrow 9 AM", NO_TIME),
        ("remind me to finish it before 5 PM", NO_TIME),
        ("remind me to call on the 5th at 5", NO_TIME),
        ("remind me at 5 on the 5th to call", NO_TIME),
        ("remind me to call on 5 January at 5", NO_TIME),
        # a date before the text: taking the time alone would set it for today
        ("remind me on 5 January to call Rahim at 5", NO_TIME),
        ("remind me on January 5 to call Rahim at 5", NO_TIME),
        ("remind me 5 January to call Rahim at 5", NO_TIME),
        ("remind me January 5th to call Rahim at 5", NO_TIME),
        ("remind me on 5th January 2027 to call at 5", NO_TIME),
        ("remind me next week to call Rahim at 5", NO_TIME),
        ("remind me next week to call at 5 PM", NO_TIME),
        ("remind me next month to pay rent at 10", NO_TIME),
        ("remind me next year to renew at 9", NO_TIME),
        ("remind me this weekend to call mum at 5", NO_TIME),
        ("remind me on the weekend to call mum at 5", NO_TIME),
        ("remind me on the 15th to pay rent at 10", NO_TIME),
        ("remind me on 15th to pay rent at 10", NO_TIME),
        ("remind me the 15th to pay rent at 10", NO_TIME),
        ("remind me on the 15th of next month to pay at 5", NO_TIME),
        ("remind me on 5/1 to call Rahim at 5", NO_TIME),
        ("remind me in January to renew at 5", NO_TIME),
        ("remind me at 3 on 15th to pay rent", NO_TIME),
        ("remind me at 3 on 5/1 to pay rent", NO_TIME),
        ("remind me at 3 on the weekend to call", NO_TIME),
        ("remind me to call Rahim on 5th at 5", NO_TIME),
        ("remind me to call Rahim on 5/1 at 5", NO_TIME),
        ("remind me to call Rahim on the weekend at 5", NO_TIME),
        ("remind me at 5", NO_TEXT),
        ("remind me at 5 to.", NO_TEXT),
        ("remind me in 20 minutes", NO_TEXT),
        ("remind me", NOTHING),
        ("remind me tomorrow", NOTHING),
        ("remind me today at 9 AM to eat", PAST),
        ("remind me today at noon to eat", PAST),
        ("remind me in 400 days to renew", FAR),
        ("remind me in 999999999 weeks to renew", FAR),
        ("remind me in 999999999 hours to renew", FAR),
        ("remind me at 5 to " + "x" * 201, LONG),
        ("remind me at 5 to " + "word " * 500, LONG),
    ],
)
def test_what_is_missing_or_wrong(said, problem):
    assert read_reminder(said, NOW) == problem


@pytest.mark.parametrize(
    "said",
    [
        "every day at 9 to take medicine",
        "to take medicine every day at 9",
        "at 9 every day to take medicine",
        "at 9 to take medicine every day",
        "to take medicine at 9 daily",
        "to take medicine at 9 every day please",
        "to take medicine daily, at 9",
        "daily at 9 to take medicine",
        "everyday at 9 to run",
        "each morning at 8 to run",
        "every Monday at 5 to report",
        "to report at 5 every Monday",
        "on Fridays at 5 to call",
        "every weekend to clean",
        "every hour to drink water",
        "to drink water every hour",
        "to drink water every 2 hours",
        "every half an hour to stand up",
        "every other day at 5 to water the plants",
        "to water the plants once a week at 5",
        "twice a day to brush",
        "to back up weekly",
        "tomorrow to call at 5 every day",
        "at 9 every day",
    ],
)
def test_a_reminder_that_would_repeat_is_refused(said):
    assert read_reminder(f"remind me {said}", NOW) == REPEATS


@pytest.mark.parametrize(
    "said, text",
    [
        ("remind me at 5-2 call Rahim", "call Rahim"),  # "at five to call", as the recogniser writes it
        ("remind me tomorrow at 9-2-Send the report", "Send the report"),
        ("remind me at 5 2 eggs need boiling", "2 eggs need boiling"),
    ],
)
def test_a_2_joined_to_the_time_by_a_hyphen_is_to(said, text):
    assert read_reminder(said, NOW).text == text


@pytest.mark.parametrize(
    "said, due, text",
    [
        ("remind me on Friday to call Rahim at 5", at(1, 17, month=1, year=2027), "call Rahim"),
        # not dates: a floor, a count, and what comes after "to"
        ("remind me to check the 2nd floor at 5", at(30, 17), "check the 2nd floor"),
        ("remind me at 5 on the 2nd floor", at(30, 17), "on the 2nd floor"),
        ("remind me at 5 to plan the weekend", at(30, 17), "plan the weekend"),
        ("remind me at 5 to send the May 5 invoice", at(30, 17), "send the May 5 invoice"),
        ("remind me at 5 to call Rahim on 5 January", at(30, 17), "call Rahim on 5 January"),
        ("remind me to prepare for tomorrow at 5", at(30, 17), "prepare for tomorrow"),
        ("remind me to pack for the day after tomorrow at 5", at(30, 17), "pack for the day after tomorrow"),
        ("remind me to book a table for tonight at 5", at(30, 17), "book a table for tonight"),
        ("remind me to call her tomorrow at 5", at(31, 17), "call her"),
        ("remind me to see my doctor about the pain tomorrow at 5", at(31, 17), "see my doctor about the pain"),
        ("remind me to add 1/2 cup of milk at 5", at(30, 17), "add 1/2 cup of milk"),
    ],
)
def test_words_like_a_date_that_belong_to_the_text(said, due, text):
    assert read_reminder(said, NOW) == Reminder(due, text)


def test_two_hundred_characters_are_taken():
    assert read_reminder("remind me at 5 to " + "x" * 200, NOW) == Reminder(at(30, 17), "x" * 200)


def test_the_text_keeps_capitals_and_loses_line_breaks():
    assert read_reminder("remind me at 5 to call\nMr. Ali\x07 NOW!", NOW).text == "call Mr. Ali NOW"


def test_in_minutes_counts_real_time_across_daylight_saving(zone):
    zone("Europe/London")
    before_spring = datetime(2027, 3, 28, 0, 50)  # clocks go from 1:00 to 2:00
    before_autumn = datetime(2027, 10, 31, 1, 50)  # first time round; they go back at 2:00

    spring = read_reminder("remind me in 20 minutes to eat", before_spring).due
    autumn = read_reminder("remind me in 20 minutes to eat", before_autumn).due

    assert spring == datetime(2027, 3, 28, 2, 10)
    assert autumn == datetime(2027, 10, 31, 1, 10) and autumn.fold == 1
    assert autumn.timestamp() - before_autumn.timestamp() == 1200


def test_a_time_of_day_is_wall_time_across_daylight_saving(zone):
    zone("Europe/London")

    due = read_reminder("remind me tomorrow at 9 to eat", datetime(2027, 3, 27, 14, 0)).due

    assert due == datetime(2027, 3, 28, 9, 0)
    assert due.timestamp() - datetime(2027, 3, 27, 9, 0).timestamp() == 23 * 3600
    # the second time the clock shows 1:30, "1:45 AM" is still to come
    again = datetime(2027, 10, 31, 1, 30, fold=1)
    soon = read_reminder("remind me at 1:45 AM to eat", again).due
    assert soon.timestamp() - again.timestamp() == 15 * 60


class Clock:
    now = NOW

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def path(tmp_path):
    return tmp_path / "share" / "reminders.json"


@pytest.fixture
def store(path, clock):
    return Reminders(path, clock)


def test_adding_says_what_was_understood(store):
    assert store.add(Reminder(at(30, 17), "call Rahim")) == Outcome(True, "I'll remind you today at 5:00 PM: call Rahim")
    assert store.add(Reminder(at(31, 0), "sleep")) == Outcome(True, "I'll remind you tomorrow at 12:00 AM: sleep")
    assert store.add(Reminder(at(5, 9, 5, month=3, year=2027), "pay")) == Outcome(
        True, "I'll remind you on 5 March 2027 at 9:05 AM: pay")


def test_a_day_of_the_week_is_named_by_its_date(store):
    reminder = read_reminder("remind me on Friday at 5 to call Rahim", NOW)

    assert store.add(reminder) == Outcome(True, "I'll remind you on 1 January at 5:00 PM: call Rahim")


def test_a_later_day_of_this_year_has_no_year(path, clock):
    clock.now = at(1, 10, month=3)

    reply = Reminders(path, clock).add(Reminder(at(5, 12, month=4), "pay")).reply

    assert reply == "I'll remind you on 5 April at 12:00 PM: pay"


def test_the_file_is_the_users_only_and_readable(store, path):
    store.add(Reminder(at(30, 17), "রহিম"))

    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert json.loads(path.read_text()) == {"reminders": [{"due": "2026-12-30T17:00:00+00:00", "text": "রহিম"}]}


def test_due_once_and_then_removed(store, path, clock):
    store.add(Reminder(at(30, 17), "call Rahim"))

    clock.now = datetime(2026, 12, 30, 16, 59, 59)
    assert store.due() == []
    clock.now = at(30, 17)
    assert store.due() == ["Reminder: call Rahim"]
    assert store.due() == []
    assert json.loads(path.read_text()) == {"reminders": []}
    assert Reminders(path, clock).due() == []


def test_what_was_missed_is_said_with_its_time_soonest_first(store, path, clock):
    store.add(Reminder(at(31, 9), "second"))
    store.add(Reminder(at(30, 17), "first"))

    clock.now = at(31, 10)
    assert Reminders(path, clock).due() == [
        "Reminder for yesterday at 5:00 PM: first",
        "Reminder for today at 9:00 AM: second",
    ]


def test_a_reminder_for_a_date_is_not_one_for_on_it(store, path, clock):
    store.add(Reminder(at(5, 17, month=1, year=2027), "call"))
    assert store.cancel_last() == Outcome(True, "Cancelled the reminder for 5 January at 5:00 PM: call")

    store.add(Reminder(at(31, 9), "eat"))
    clock.now = at(2, 10, month=1, year=2027)
    assert Reminders(path, clock).due() == ["Reminder for 31 December at 9:00 AM: eat"]


def test_they_outlive_a_restart_and_a_change_of_time_zone(store, path, clock, zone):
    store.add(Reminder(at(30, 17), "call"))
    zone("Asia/Dhaka")  # 17:00 UTC is 23:00 there
    clock.now = at(30, 22, 59)
    again = Reminders(path, clock)

    assert again.due() == []
    clock.now = at(30, 23)
    assert again.due() == ["Reminder: call"]


def test_the_clock_set_back_makes_it_wait(store, clock):
    store.add(Reminder(at(30, 17), "call"))
    clock.now = at(30, 10)
    assert store.due() == []
    clock.now = at(30, 18)
    assert store.due() == ["Reminder for today at 5:00 PM: call"]


def test_asking_what_is_due_reads_no_file(store, clock, monkeypatch):
    store.add(Reminder(at(30, 17), "call"))
    empty = Reminders(store.path.with_name("none.json"), clock)

    def touched(*args, **options):
        raise AssertionError("the file was looked at")

    for name in ("open", "stat", "exists", "is_file"):
        monkeypatch.setattr(f"pathlib.Path.{name}", touched)
    assert [store.due(), empty.due()] == [[], []]


def test_listing_the_next_three(store):
    assert store.upcoming() == NONE
    for hour, text in ((19, "c"), (17, "a"), (18, "b")):
        store.add(Reminder(at(30, hour), text))

    assert store.upcoming() == Outcome(
        True, "Your reminders: today at 5:00 PM: a; today at 6:00 PM: b; today at 7:00 PM: c")
    store.add(Reminder(at(31, 9), "d"))
    store.add(Reminder(at(31, 10), "e"))
    assert store.upcoming().reply.endswith("; today at 7:00 PM: c; and 2 more")


def test_cancelling_the_one_added_last(store, path, clock):
    assert store.cancel_last() == NONE
    store.add(Reminder(at(31, 9), "first added"))
    store.add(Reminder(at(30, 17), "added last"))

    assert store.cancel_last() == Outcome(True, "Cancelled the reminder for today at 5:00 PM: added last")
    assert Reminders(path, clock).upcoming().reply == "Your reminders: tomorrow at 9:00 AM: first added"


def test_cancelling_all(store, path, clock):
    assert store.cancel_all() == NONE
    store.add(Reminder(at(30, 17), "a"))
    assert store.cancel_all() == Outcome(True, "The reminder is cancelled")
    store.add(Reminder(at(30, 17), "a"))
    store.add(Reminder(at(30, 18), "b"))
    assert store.cancel_all() == Outcome(True, "All reminders are cancelled")
    assert Reminders(path, clock).upcoming() == NONE


@pytest.mark.parametrize(
    "reminder, problem",
    [
        (Reminder(at(30, 13), "late"), PAST),
        (Reminder(NOW + timedelta(days=400), "far"), FAR),
        (Reminder(at(30, 17), "x" * 201), LONG),
        (Reminder(at(30, 17), " \n "), NO_TEXT),
    ],
)
def test_the_store_keeps_to_the_limits(store, path, reminder, problem):
    assert store.add(reminder) == problem
    assert not path.exists()


def test_a_time_that_has_only_just_passed_is_still_taken(store, clock):
    assert store.add(Reminder(NOW - timedelta(seconds=2), "now")).ok
    assert store.due() == ["Reminder: now"]


def test_at_most_a_hundred(store):
    for number in range(100):
        assert store.add(Reminder(at(30, 17), str(number))).ok

    assert store.add(Reminder(at(30, 17), "more")) == Outcome(False, "There are already 100 reminders")


def fail(*args, **options):
    raise OSError("disk full")


def test_a_write_that_fails_is_said(store, path, clock, monkeypatch):
    store.add(Reminder(at(30, 17), "kept"))
    monkeypatch.setattr(reminders, "atomic_write", fail)

    assert store.add(Reminder(at(30, 18), "lost")) == Outcome(False, "I couldn't save the reminder")
    assert store.cancel_all() == Outcome(False, "I couldn't cancel the reminder")
    assert store.cancel_last() == Outcome(False, "I couldn't cancel the reminder")
    assert store.upcoming().reply == "Your reminders: today at 5:00 PM: kept"
    clock.now = at(30, 19)  # still announced once, though the file cannot be changed
    assert store.due() == ["Reminder for today at 5:00 PM: kept"]
    assert store.due() == []


DAMAGED = "Your reminders file was damaged, so I set it aside"


@pytest.mark.parametrize(
    "content",
    [b"{", b"", b"[]", b'{"reminders": 5}', b'{"other": []}', b"\xff\xfe", b"[" * 100_000, b" " * 2_000_000],
)
def test_a_damaged_file_is_set_aside_and_said(path, clock, content):
    path.parent.mkdir()
    path.write_bytes(content)

    store = Reminders(path, clock)

    assert store.due() == [DAMAGED]
    assert store.due() == []
    assert path.with_name("reminders.json.damaged").read_bytes() == content
    assert store.add(Reminder(at(30, 17), "new")).ok


@pytest.mark.parametrize("due", [
    "9999-12-31T23:59:59", "9999-12-31T23:59:59+00:00", "9999-06-01T12:00:00", "0001-01-02T00:00:00+00:00",
])
def test_a_year_at_the_end_of_the_calendar_cannot_be_used(path, clock, due, zone):
    """Written by hand: such a time cannot be written back in every time zone."""
    zone("America/New_York")
    path.parent.mkdir()
    path.write_text(json.dumps({"reminders": [{"due": due, "text": "x"}, {"due": "2027-01-01T10:00:00", "text": "keep"}]}))

    store = Reminders(path, clock)

    assert store.due() == [DAMAGED]
    assert store.add(Reminder(at(31, 17), "new")).ok
    assert store.upcoming().reply.endswith("keep") and ": x" not in store.upcoming().reply


def test_the_good_entries_of_a_damaged_file_are_kept(path, clock):
    content = json.dumps({"reminders": [
        {"due": "2026-12-30T17:00:00+00:00", "text": "good"},
        {"due": "soon", "text": "bad time"},
        {"due": "2026-12-30T17:00:00", "text": 5},
        {"due": "0001-01-01T00:00:00+14:00", "text": "out of range"},
        {"text": "no time"},
        "nonsense",
        {"due": "2026-12-30T18:00:00", "text": "no\nzone"},
    ]})
    path.parent.mkdir()
    path.write_text(content)

    store = Reminders(path, clock)

    assert store.upcoming().reply == "Your reminders: today at 5:00 PM: good; today at 6:00 PM: no zone"
    assert path.with_name("reminders.json.damaged").read_text() == content
    assert Reminders(path, clock).upcoming() == store.upcoming()


def test_an_earlier_set_aside_file_is_not_overwritten(path, clock):
    path.parent.mkdir()
    for content in ("one", "two", "three"):
        path.write_text(content)
        Reminders(path, clock)

    assert [path.with_name(name).read_text() for name in (
        "reminders.json.damaged", "reminders.json.damaged-2", "reminders.json.damaged-3"
    )] == ["one", "two", "three"]


def test_a_file_that_cannot_be_read_or_moved_is_left_alone(path, clock, monkeypatch):
    path.parent.mkdir()
    path.write_text("not json")
    monkeypatch.setattr(reminders.os, "rename", fail)

    store = Reminders(path, clock)

    assert store.due() == ["I couldn't read your reminders"]
    assert store.add(Reminder(at(30, 17), "new")) == Outcome(False, "I couldn't save the reminder")
    assert store.upcoming() == Outcome(False, "I couldn't read your reminders")
    assert store.cancel_all() == Outcome(False, "I couldn't read your reminders")
    assert store.cancel_last() == Outcome(False, "I couldn't read your reminders")
    assert path.read_text() == "not json"


def test_something_that_is_no_file_does_not_stop_sarah(path, clock):
    path.mkdir(parents=True)

    store = Reminders(path, clock)

    assert store.due() == ["I couldn't read your reminders"]
    assert path.is_dir()


def test_an_edit_by_hand_while_running_is_not_lost(store, path, clock):
    store.add(Reminder(at(30, 17), "a"))
    data = json.loads(path.read_text())
    data["reminders"].append({"due": "2026-12-30T18:00:00+00:00", "text": "by hand"})
    path.write_text(json.dumps(data))

    store.add(Reminder(at(30, 19), "c"))

    assert store.upcoming().reply == "Your reminders: today at 5:00 PM: a; today at 6:00 PM: by hand; today at 7:00 PM: c"


def test_a_file_damaged_while_running_is_set_aside_before_the_next_write(store, path):
    store.add(Reminder(at(30, 17), "a"))
    path.write_text("oops, a typo")

    assert store.add(Reminder(at(30, 19), "c")).ok
    assert path.with_name("reminders.json.damaged").read_text() == "oops, a typo"
    assert store.due() == [DAMAGED]


def test_where_they_are_kept():
    assert reminders.default_path().parts[-4:] == (".local", "share", "sarah", "reminders.json")


@pytest.mark.parametrize(
    "said",
    ["for me . " * 60, "in 1 minute and " * 37, "in the morning " * 40, "please " * 85, "at 5 " * 120, "1 " * 299],
)
def test_the_longest_input_is_quick(said):
    began = time.monotonic()
    read_reminder("remind me x " + said, NOW)
    assert time.monotonic() - began < 0.5
