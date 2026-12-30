"""Reminders: reading one from what was said, and keeping them until they are due."""

import json
import math
import os
import re
import unicodedata
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path

from sarah.config import atomic_write
from sarah.facts import MONTHS
from sarah.numbers import TimeOfDay, in_half, read_number, read_time, tokens
from sarah.outcome import Outcome

MOST = 100  # reminders kept at once
LONGEST_TEXT = 200  # characters
FURTHEST_S = 366 * 24 * 60 * 60  # a year
MOST_SAID = 600  # characters after "remind me" that are worth reading
MOST_BYTES = 1_000_000  # far more than any real file
_JUST_PASSED_S = 60  # between reading "at 5" and adding it, 5 may have struck
_LATE_S = 120  # announced this long after its time, a reminder is said with it

NO_TIME = Outcome(False, "When should I remind you? Say at 5 PM, or in 20 minutes")
NO_TEXT = Outcome(False, "What should I remind you about?")
NOTHING = Outcome(False, "What should I remind you about, and when?")
PAST = Outcome(False, "That time has already passed")
FAR = Outcome(False, "A reminder can be at most a year ahead")
LONG = Outcome(False, "A reminder can be at most 200 characters")
FULL = Outcome(False, "There are already 100 reminders")
NONE = Outcome(False, "There are no reminders")
NOT_SAVED = Outcome(False, "I couldn't save the reminder")
NOT_CANCELLED = Outcome(False, "I couldn't cancel the reminder")
UNREADABLE = Outcome(False, "I couldn't read your reminders")
REPEATS = Outcome(False, "I can't repeat a reminder yet")
DAMAGED = "Your reminders file was damaged, so I set it aside"


@dataclass(frozen=True)
class Reminder:
    due: datetime  # local time
    text: str


@dataclass(frozen=True)
class _When:
    """What was said about the time of a reminder."""

    day: int | None = None  # days from today
    weekday: tuple[int, bool] | None = None  # Monday is 0; True for "next", which is never today
    half: str = ""  # "am", "pm" or "night", from "tomorrow evening" and the like
    time: TimeOfDay | None = None
    bare: bool = False  # the time was said without "at"
    delay: tuple[float, float] | None = None  # "in ...": seconds, and whole days

    @property
    def dated(self) -> bool:
        return self.day is not None or self.weekday is not None


_ASKED = re.compile(r"\W*(?:(?:please|can you|could you|hey)\b\W*)*remind me\b", re.IGNORECASE)
_DAY_PARTS = [
    (said.split(), day, half)
    for said, day, half in (
        ("the day after tomorrow", 2, ""), ("day after tomorrow", 2, ""),
        ("tomorrow morning", 1, "am"), ("tomorrow afternoon", 1, "pm"), ("tomorrow evening", 1, "pm"),
        ("tomorrow night", 1, "night"), ("tomorrow", 1, ""),
        ("this morning", 0, "am"), ("this afternoon", 0, "pm"), ("this evening", 0, "pm"),
        ("today morning", 0, "am"), ("today afternoon", 0, "pm"), ("today evening", 0, "pm"),
        ("tonight", 0, "night"), ("today", 0, ""),
        ("in the morning", None, "am"), ("in the afternoon", None, "pm"), ("in the evening", None, "pm"),
        ("in the night", None, "night"), ("at night", None, "night"),
    )
]
_SECONDS = {
    word: size
    for size, words in ((1, "second seconds sec secs"), (60, "minute minutes min mins"), (3600, "hour hours hr hrs"))
    for word in words.split()
}
_DAYS = {"day": 1, "days": 1, "week": 7, "weeks": 7}
_PARTS = {"half": 0.5, "quarter": 0.25}
_PUNCTUATION = {",", ".", "?", "!", ":", ";", "-", "…", "।"}
_POLITE = (["please"], ["thanks"], ["thank", "you"], ["for", "me"])
_WEEKDAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
# what may stand before a day of the week, and whether that rules out today
_BEFORE_WEEKDAY = [
    (said.split(), never_today)
    for said, never_today in (
        ("on this coming", True), ("this coming", True), ("on coming", True), ("on next", True),
        ("coming", True), ("next", True), ("on this", False), ("on", False), ("this", False), ("", False),
    )
]
# after one of these, "tomorrow" and the like are part of the text too: "prepare for tomorrow".
# Not "her" or "my": "call her tomorrow" is about tomorrow.
_BEFORE_A_DAY_IN_THE_TEXT = set("for about of until till before after by from to than".split())
_HALVES = {"morning": "am", "afternoon": "pm", "evening": "pm", "night": "night"}
# after one of these, a day of the week or a time without "at" is part of the text: "the meeting to 5 PM"
_IN_THE_TEXT = set(
    "last previous past the a an my our your his her their for about of until till before after by from to than "
    "and or every each black good".split()
)
_ANY_WEEKDAY = "|".join(_WEEKDAYS)
_MONTH = "|".join(month.lower() for month in MONTHS)
_NTH = r"(?: (?:st|nd|rd|th))?"
_MONTH_DAY = rf"(?:\d+{_NTH} (?:of )?(?:{_MONTH})|(?:{_MONTH}) \d+{_NTH}|\d+ / \d+)"
# a day of the month by itself, but not "on the 2nd floor"
_DAY_ALONE = r"\d+ (?:st|nd|rd|th)(?= (?:to|that|about|and|at|,|of (?:next|this|the) month)(?: |$)|$)"
# a day that cannot be read, beside the time: taking the time alone would pick the wrong day
_OTHER_DAY = (
    rf"(?:(?:on the|over the|on|next|this) weekend|next (?:week|month|year)"
    rf"|on (?:the )?{_MONTH_DAY}"
    rf"|(?:{_ANY_WEEKDAY}) (?:the )?\d+{_NTH} (?:of )?(?:{_MONTH})"
    rf"|on (?:the )?{_DAY_ALONE})"
)
_OTHER_DAY_BEFORE = re.compile(rf"(?:^| ){_OTHER_DAY}$")
_OTHER_DAY_AFTER = re.compile(rf"{_OTHER_DAY}(?: |$)")
# where the text would begin it can only be saying when, so "on" may be left out
_OTHER_DAY_FIRST = re.compile(rf"(?:{_OTHER_DAY}|(?:the )?(?:{_MONTH_DAY}|{_DAY_ALONE})|in (?:{_MONTH}))(?: |$)")
_DATE = re.compile(rf"(?:the )?\d+{_NTH} (?:of )?(?:{_MONTH})(?: |$)")  # as in "Friday 5 January"
_NOT_A_NOUN = "".join(rf"(?<!\b{word} )" for word in "the a an my our your his her their".split())
_REPEAT = (
    r"(?:(?:every|each) (?:(?:single|other|alternate|half|a|an|\d+|one|two|three|four|five|six|ten|fifteen|thirty) )*"
    rf"(?:days?|mornings?|afternoons?|evenings?|nights?|weekdays?|weekends?|weeks?|months?|years?|hours?|minutes?"
    rf"|(?:{_ANY_WEEKDAY})s?)"
    r"|(?:once|twice) (?:a|an|per|every) (?:day|week|month|year|hour)"
    rf"|(?:on )?(?:{_ANY_WEEKDAY})s"
    rf"|{_NOT_A_NOUN}(?:(?:once|twice) )?(?:everyday|daily|weekly|monthly|yearly|hourly|nightly))"
)
_REPEAT_FIRST = re.compile(rf"{_REPEAT}(?: |$)")
_REPEAT_LAST = re.compile(rf"(?:^| ){_REPEAT}$")


def _at(words: list[str], i: int) -> str:
    return words[i] if i < len(words) else ""


def _day_part(words: list[str], i: int) -> tuple | None:
    """"tomorrow evening" and the like, or a day of the week: day, weekday, half and the end."""
    for said, day, half in _DAY_PARTS:
        if words[i : i + len(said)] == said:
            j = i - 1 - (i > 0 and words[i - 1] == "the")  # "for the day after tomorrow"
            if day is not None and j >= 0 and words[j] in _BEFORE_A_DAY_IN_THE_TEXT:
                return None
            return day, None, half, i + len(said)
    for said, never_today in _BEFORE_WEEKDAY:
        j = i + len(said)
        if words[i:j] == said and _at(words, j) in _WEEKDAYS:
            if i and words[i - 1] in _IN_THE_TEXT:
                return None
            half = _HALVES.get(_at(words, j + 1), "")
            return None, (_WEEKDAYS.index(words[j]), never_today), half, j + 1 + bool(half)
    return None


def _and_a_half(words: list[str], i: int) -> bool:
    return words[i : i + 3] == ["and", "a", "half"]


def _span(words: list[str], i: int) -> tuple[float, str, int] | None:
    """One "20 minutes", "an hour and a half" or "half an hour": how many, of what, and the end."""
    j = i + (_at(words, i) in ("a", "an") and _at(words, i + 1) in _PARTS)
    if _at(words, j) in _PARTS:
        amount, j = _PARTS[words[j]], j + 1
        j += _at(words, j) == "of"
        j += _at(words, j) in ("a", "an")
    else:
        if found := read_number(words, i):
            amount, j = float(found[0]), found[1]
        elif _at(words, i) in ("a", "an"):
            amount, j = 1.0, i + 1
        else:
            return None
        if _and_a_half(words, j):
            amount, j = amount + 0.5, j + 3
    unit = _at(words, j)
    if unit not in _SECONDS and unit not in _DAYS:
        return None
    j += 1
    if _and_a_half(words, j):
        amount, j = amount + 0.5, j + 3
    return amount, unit, j


def _duration(words: list[str], i: int) -> tuple[float, float, int] | None:
    """What follows "in": the seconds, the days, and the end."""
    seconds, days, end = 0.0, 0.0, None
    while found := _span(words, i if end is None else end + (_at(words, end) == "and")):
        amount, unit, end = found
        if unit in _DAYS:
            days += amount * _DAYS[unit]
        else:
            seconds += amount * _SECONDS[unit]
    if end is None:
        return None
    if days % 1:  # "in a day and a half"
        seconds, days = seconds + days % 1 * 86400, days // 1
    return seconds, days, end


def _from_now(words: list[str], i: int) -> int:
    """Where "later" or "from now" at `words[i]` ends; `i` if it is neither."""
    if _at(words, i) == "later":
        return i + 1
    return i + 2 if words[i : i + 2] == ["from", "now"] else i


def _clear_without_at(said: list[str], dated: bool) -> bool:
    """Whether these words are a time even without "at": "5 eggs" is not."""
    if "am" in said or "pm" in said or any(":" in word for word in said):
        return True
    return dated and not {"noon", "midday", "midnight"}.isdisjoint(said)


def _delay(words: list[str], i: int) -> tuple[float, float, int] | None:
    """"in 20 minutes", "after an hour", "10 minutes later", "five minutes from now"."""
    if words[i] in ("in", "after") and (found := _duration(words, i + 1)):
        seconds, days, end = found
        return seconds, days, _from_now(words, end)
    if found := _duration(words, i):
        seconds, days, end = found
        if (later := _from_now(words, end)) > end:
            return seconds, days, later
    return None


def _when(words: list[str], start: int) -> tuple[_When, int] | None:
    """Everything about the time from `words[start]` on, and where it ends."""
    when, i = _When(), start
    while i < len(words):
        if part := _day_part(words, i):
            day, weekday, half, end = part
            if (day is not None or weekday) and when.dated:
                break
            when = replace(
                when, day=when.day if day is None else day, weekday=weekday or when.weekday, half=half or when.half
            )
        elif words[i] == "at" and when.time is None and (found := read_time(words, i + 1)):
            time, end = found
            if when.delay and when.delay[0]:
                break
            when = replace(when, time=time)
        elif when.delay is None and (found := _delay(words, i)):
            seconds, days, end = found
            if when.time and seconds:
                break
            when = replace(when, delay=(seconds, days))
        # "remind me 5 PM", "tomorrow 9 AM"
        elif (
            when.time is None and not (when.delay and when.delay[0])
            and (found := read_time(words, i)) and _clear_without_at(words[i : found[1]], when.dated)
        ):
            time, end = found
            when = replace(when, time=time, bare=True)
        else:
            break
        i = end
    return (when, i) if i > start else None


def _without_politeness(words: list[str], end: int) -> int:
    """Where `words[:end]` ends once "please" and the like, and punctuation, are left off."""
    for polite in _POLITE:
        if words[max(end - len(polite), 0) : end] == polite:
            end -= len(polite)
    while end and words[end - 1] in _PUNCTUATION:
        end -= 1
    return end


def _last_when(words: list[str], first: int) -> tuple[_When, int] | None:
    """The time said last: what it is, and where it starts."""
    end = len(words)
    while True:
        for start in range(first, end):
            found = _when(words[:end], start)
            if found and found[1] == end:
                # as is a time without "at" after "to", or after "to tomorrow" and the like
                day_in_text = start > 1 and words[start - 1] in ("today", "tonight", "tomorrow")
                if found[0].bare and start and (
                    words[start - 1] in _IN_THE_TEXT or (day_in_text and words[start - 2] in _BEFORE_A_DAY_IN_THE_TEXT)
                ):
                    return None
                return found[0], start
        shorter = _without_politeness(words, end)
        if shorter == end:
            return None
        end = shorter


def _repeats(words: list[str], start: int, end: int) -> bool:
    """Whether "every day" or the like stands next to the time, or at either end."""
    for part in (words[: _without_politeness(words, len(words))], words[start:end]):
        said = " ".join(word for word in part if word not in _PUNCTUATION)
        if _REPEAT_FIRST.match(said) or _REPEAT_LAST.search(said):
            return True
    return False


def _split(words: list[str]) -> tuple[_When | None, int, int]:
    """The time, and from which word to which the text goes. None for the time: there is none."""
    start, end = 0, len(words)
    if leading := _when(words, 0):
        when, start = leading
        if not (when.time or when.delay) and (last := _last_when(words, start)):  # only a day so far
            later, i = last
            if not later.dated:
                when = replace(later, day=when.day, weekday=when.weekday, half=when.half or later.half)
                end = i
        rest = " ".join(words[start:])
        if when.time and (_OTHER_DAY_AFTER.match(rest) or (when.weekday and _DATE.match(rest))):
            return None, start, end
    elif last := _last_when(words, 0):
        when, end = last
    else:
        return None, start, end
    text = " ".join(words[start:end]).lstrip(" ".join(_PUNCTUATION))
    if _OTHER_DAY_FIRST.match(text):
        return None, start, end
    if end < len(words) and when.time and _OTHER_DAY_BEFORE.search(" ".join(words[:end])):
        return None, start, end
    return when, start, end


def _moments(day: date, time: TimeOfDay) -> list[datetime]:
    """When on that day it can be that time, soonest first."""
    midnight = datetime.combine(day, datetime.min.time())
    if time.exact:
        return [midnight.replace(hour=time.hour, minute=time.minute)]
    # without AM or PM: between 6 in the morning and midnight, so a bare 12 is noon
    minutes = (hour * 60 + time.minute for hour in (time.hour % 12, time.hour % 12 + 12))
    return [midnight + timedelta(minutes=m) for m in minutes if m >= 6 * 60]


def _first_after(moments: list[datetime], now: datetime) -> datetime | None:
    for moment in moments:
        for fold in (0, 1):  # when the clocks go back, a time comes twice
            if (again := moment.replace(fold=fold)).timestamp() > now.timestamp():
                return datetime.fromtimestamp(again.timestamp())  # and one that is skipped, later
    return None


def _on_day(day: int, half: str, time: TimeOfDay, now: datetime) -> datetime | None:
    """The time on the day that many days from now; None when it has passed."""
    moments = _moments(now.date() + timedelta(days=day), time)
    # "tonight at 1" and "today at midnight" come after the evening of that day
    small_hours = half == "night" and time.hour < 5
    still_night = day == 0 and now.hour < 5 and _first_after(moments, now)
    if (small_hours and not still_night) or (day == 0 and time.exact and (time.hour, time.minute) == (0, 0)):
        moments = _moments(now.date() + timedelta(days=day + 1), time)
    return _first_after(moments, now)


def _due(when: _When, now: datetime) -> datetime | Outcome:
    day, time = when.day, when.time
    if when.delay:
        seconds, days = when.delay
        if seconds > FURTHEST_S or days > FURTHEST_S / 86400:
            return FAR
        if not (seconds or days) or when.dated or (time and (seconds or not days)):
            return NO_TIME
        later = now + timedelta(days=days)
        if not time:
            return datetime.fromtimestamp(later.timestamp() + seconds)
        day = int(days)
    if time is None or (time := in_half(time, when.half)) is None:
        return NO_TIME
    if when.weekday:
        number, never_today = when.weekday
        day = (number - now.weekday()) % 7 or (7 if never_today else 0)
        # "on Wednesday" said on a Wednesday is today only while the time is still ahead
        return _on_day(day, when.half, time, now) or _on_day(day or 7, when.half, time, now) or PAST
    if day is None:
        today = now.date()
        found = (_first_after(_moments(today + timedelta(days=n), time), now) for n in (0, 1))
        return next(moment for moment in found if moment)
    return _on_day(day, when.half, time, now) or PAST


def _clean(text: str) -> str:
    """On one line, without control characters or final punctuation."""
    text = "".join(" " if unicodedata.category(c) in ("Cc", "Cs", "Zl", "Zp") else c for c in text)
    return " ".join(text.split()).rstrip(" .?!,;:…।-–—")


def _limits(ahead_s: float, text: str) -> Outcome | None:
    if not text:
        return NO_TEXT
    if len(text) > LONGEST_TEXT:
        return LONG
    if ahead_s < -_JUST_PASSED_S:
        return PAST
    return FAR if ahead_s > FURTHEST_S else None


def asks_for_reminder(text: str) -> bool:
    """Whether the words after "Sarah" ask for a reminder, understood or not."""
    return _ASKED.match(text) is not None


def read_reminder(text: str, now: datetime) -> Reminder | Outcome | None:
    """The reminder asked for in the words after "Sarah".

    None when they ask for none; an `Outcome` saying what is missing or wrong when they do ask.
    """
    asked = _ASKED.match(text)
    if not asked:
        return None
    body = text[asked.end() :].lstrip(" ,.:;!?-—–")
    if len(body) > MOST_SAID:
        return LONG
    found = tokens(body)
    words = [token.text for token in found]
    while words and words[-1] in _PUNCTUATION:
        words.pop()
    when, start, end = _split(words)
    if _repeats(words, start, end):
        return REPEATS

    if when and words[start : start + 2] == ["-", "2"]:
        start += 2  # "at 5-2 call": the recogniser's "five to call"
    while start < end and words[start] in _PUNCTUATION:
        start += 1
    if start < end and words[start] in ("to", "that", "about", "for", "of", "and"):
        start += 1
    while start < end and words[start] in _PUNCTUATION:
        start += 1
    while start < end and words[end - 1] in _PUNCTUATION:
        end -= 1
    said = _clean(body[found[start].start : found[end - 1].end]) if start < end else ""

    due = _due(when, now) if when else NO_TIME
    if isinstance(due, Outcome):
        return NOTHING if due == NO_TIME and not said else due
    return _limits(due.timestamp() - now.timestamp(), said) or Reminder(due, said)


def _when_words(due: datetime, now: datetime) -> str:
    """"today at 5:00 PM", "on 5 March at 9:00 AM"."""
    ahead = (due.date() - now.date()).days
    day = {-1: "yesterday", 0: "today", 1: "tomorrow"}.get(ahead)
    if day is None:
        day = f"on {due.day} {MONTHS[due.month - 1]}" + (f" {due.year}" if due.year != now.year and ahead > 7 else "")
    return f"{day} at {due.hour % 12 or 12}:{due.minute:02} {'AM' if due.hour < 12 else 'PM'}"


def _for_words(due: datetime, now: datetime) -> str:
    """As `_when_words`, to follow "the reminder for": "5 March at 9:00 AM", without "on"."""
    return _when_words(due, now).removeprefix("on ")


def default_path() -> Path:
    return Path.home() / ".local/share/sarah/reminders.json"


def _parse(raw: bytes) -> tuple[list[tuple[float, str]], bool]:
    """(due, text) of each reminder, and whether all of the file could be understood."""
    if len(raw) > MOST_BYTES:
        return [], False
    try:
        entries = json.loads(raw)["reminders"]
        if not isinstance(entries, list):
            return [], False
    except (ValueError, KeyError, TypeError, RecursionError):
        return [], False
    reminders, whole = [], True
    for entry in entries:
        try:
            said = datetime.fromisoformat(entry["due"])
            # at either end of the calendar a time cannot be written back in every time zone
            if not 1 < said.year < 9999:
                raise ValueError("out of range")
            due = said.timestamp()
            datetime.fromtimestamp(due)  # out of range for this computer
            text = _clean(entry["text"]) if isinstance(entry["text"], str) else ""
            if not text or len(text) > LONGEST_TEXT:
                raise ValueError("no usable text")
        except (ValueError, KeyError, TypeError, OverflowError, OSError):
            whole = False
        else:
            reminders.append((due, text))
    return reminders, whole


class Reminders:
    """The reminders, held in memory and written to a file on every change.

    A file that cannot be understood is renamed, never written over.
    """

    def __init__(self, path: Path, now=datetime.now):
        self.path = path
        self._now = now
        self._warning: str | None = None  # said by the next `due`
        self._blocked = False  # the file is there, and can be neither read nor moved
        self._load()

    def _signature(self) -> tuple | None:
        try:
            found = self.path.stat()
        except OSError:
            return None
        return found.st_ino, found.st_size, found.st_mtime_ns, found.st_ctime_ns

    def _keep(self, items: list[tuple[float, str]]) -> None:
        self._items = items  # in the order they were added
        self._soonest = min((due for due, _ in items), default=math.inf)

    def _block(self) -> None:
        self._blocked, self._warning = True, UNREADABLE.reply
        self._keep([])

    def _load(self) -> None:
        self._blocked = False
        self._keep([])
        try:
            if self.path.exists() and not self.path.is_file():
                raise OSError("not a file")  # opening a pipe would never return
            with self.path.open("rb") as file:
                raw = file.read(MOST_BYTES + 1)
        except FileNotFoundError:
            pass
        except OSError:
            self._block()
        else:
            items, whole = _parse(raw)
            self._keep(items)
            if not whole:
                self._set_aside()
        self._seen = self._signature()

    def _set_aside(self) -> None:
        aside, number = self.path.with_name(f"{self.path.name}.damaged"), 1
        try:
            while aside.exists() or aside.is_symlink():
                number += 1
                aside = self.path.with_name(f"{self.path.name}.damaged-{number}")
            os.rename(self.path, aside)
        except OSError:
            self._block()
            return
        self._warning = DAMAGED
        if self._items:
            self._save(self._items)  # the ones that could be read

    def _refresh(self) -> None:
        """Take in an edit made by hand before acting on, or writing over, the file."""
        if self._signature() != self._seen:
            self._load()

    def _save(self, items: list[tuple[float, str]]) -> bool:
        entries = [
            {"due": datetime.fromtimestamp(due).astimezone().isoformat(timespec="seconds"), "text": text}
            for due, text in items
        ]
        try:
            with atomic_write(self.path) as file:
                file.write(json.dumps({"reminders": entries}, ensure_ascii=False, indent=1).encode())
        except OSError:
            return False
        self._seen = self._signature()
        return True

    def read(self, said: str) -> Reminder | Outcome | None:
        """`read_reminder` by this clock."""
        return read_reminder(said, self._now())

    def add(self, reminder: Reminder) -> Outcome:
        self._refresh()
        now, due, text = self._now(), reminder.due.timestamp(), _clean(reminder.text)
        if problem := _limits(due - now.timestamp(), text):
            return problem
        if self._blocked:
            return NOT_SAVED
        if len(self._items) >= MOST:
            return FULL
        items = [*self._items, (due, text)]
        if not self._save(items):
            return NOT_SAVED
        self._keep(items)
        when = _when_words(reminder.due, now)
        return Outcome(True, f"I'll remind you {when}: {text}")

    def due(self) -> list[str]:
        """What to say for the reminders whose time has come, each only once.

        Asked all the time, so it touches no file until one is due.
        """
        if self._warning is None and (not self._items or self._soonest > self._now().timestamp()):
            return []
        messages, self._warning = [self._warning] if self._warning else [], None
        now = self._now()
        if self._soonest <= now.timestamp():
            self._refresh()
            taken = sorted(item for item in self._items if item[0] <= now.timestamp())
            self._keep([item for item in self._items if item[0] > now.timestamp()])
            self._save(self._items)  # before they are announced, so that a restart does not repeat them
            for due, text in taken:
                if now.timestamp() - due > _LATE_S:
                    messages.append(f"Reminder for {_for_words(datetime.fromtimestamp(due), now)}: {text}")
                else:
                    messages.append(f"Reminder: {text}")
        return messages

    def upcoming(self) -> Outcome:
        """The next three, and how many more there are."""
        self._refresh()
        if self._blocked:
            return UNREADABLE
        if not self._items:
            return NONE
        now = self._now()
        listed = "; ".join(
            f"{_when_words(datetime.fromtimestamp(due), now)}: {text}" for due, text in sorted(self._items)[:3]
        )
        more = f"; and {len(self._items) - 3} more" if len(self._items) > 3 else ""
        return Outcome(True, f"Your reminders: {listed}{more}")

    def cancel_all(self) -> Outcome:
        self._refresh()
        if self._blocked:
            return UNREADABLE
        count = len(self._items)
        if not count:
            return NONE
        if not self._save([]):
            return NOT_CANCELLED
        self._keep([])
        return Outcome(True, "The reminder is cancelled" if count == 1 else "All reminders are cancelled")

    def cancel_last(self) -> Outcome:
        """Cancel the one added last."""
        self._refresh()
        if self._blocked:
            return UNREADABLE
        if not self._items:
            return NONE
        due, text = self._items[-1]
        if not self._save(self._items[:-1]):
            return NOT_CANCELLED
        self._keep(self._items[:-1])
        when = _for_words(datetime.fromtimestamp(due), self._now())
        return Outcome(True, f"Cancelled the reminder for {when}: {text}")
