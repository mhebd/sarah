"""Spoken numbers and times of day, as the recogniser writes them."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

# one list of the words for both this module and the parser
UNITS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_TOKEN = re.compile(
    r"(?P<half>(?<![^\W\d_])[ap](?:\.\s?m(?![\w'])\.?|\s?m(?![\w'])))"
    r"|[0-9]{1,2}:[0-9]{2}(?![0-9])"
    r"|[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?(?![0-9])|[0-9]+(?:\.[0-9]+)?|\.[0-9]+"
    r"|[^\W\d_]+(?:'[^\W\d_]+)*"
    r"|\S",
    re.IGNORECASE,
)
_DIGITS = re.compile(r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?|\.[0-9]+")
_SCALES = (("million", 1_000_000), ("thousand", 1_000))
_PAST_TO = {"five": 5, "5": 5, "ten": 10, "10": 10, "twenty": 20, "20": 20, "25": 25}


@dataclass(frozen=True)
class Token:
    text: str  # in small letters; "a.m." is "am"
    start: int  # where it stood in what was said
    end: int


@dataclass(frozen=True)
class TimeOfDay:
    hour: int  # 0 to 23; 1 to 12 while it may be morning or evening
    minute: int
    exact: bool  # whether it says which: AM or PM, noon, or a 24-hour time


def tokens(text: str) -> list[Token]:
    """The words, numbers and signs of `text`. A hyphen inside a word only parts it."""
    text = text.replace("’", "'")
    found = []
    for match in _TOKEN.finditer(text):
        start, end = match.span()
        if match[0] == "-" and text[start - 1 : start].isalpha() and text[end : end + 1].isalpha():
            continue
        said = match[0].casefold()
        if match["half"]:
            said = said[0] + "m"
        found.append(Token(said, start, end))
    return found


def _at(words: Sequence[str], i: int) -> str:
    return words[i] if 0 <= i < len(words) else ""


def _below_100(words: Sequence[str], i: int) -> tuple[int, int] | None:
    word = _at(words, i)
    if word in TENS:
        value, unit = 10 * (2 + TENS.index(word)), _at(words, i + 1)
        if unit in UNITS[1:10]:
            return value + UNITS.index(unit), i + 2
        return value, i + 1
    return (UNITS.index(word), i + 1) if word in UNITS else None


def _below_1000(words: Sequence[str], i: int) -> tuple[int, int] | None:
    """Also "fifteen hundred", and "a hundred"."""
    if _at(words, i) == "hundred":
        hundreds = (1, i)
    elif _at(words, i) in ("a", "an") and _at(words, i + 1) == "hundred":
        hundreds = (1, i + 1)
    else:
        hundreds = _below_100(words, i)
    if hundreds is None:
        return None
    value, j = hundreds
    if _at(words, j) != "hundred" or not value:
        return hundreds
    value, j = value * 100, j + 1
    rest = _below_100(words, j + (_at(words, j) == "and"))
    return (value + rest[0], rest[1]) if rest and rest[0] else (value, j)


def _whole(words: Sequence[str], i: int) -> tuple[int, int] | None:
    total, j = 0, i
    for name, size in _SCALES:
        k = j + bool(total and _at(words, j) == "and")
        found = _below_1000(words, k) or ((1, k + 1) if _at(words, k) in ("a", "an") else None)
        if found and found[0] and _at(words, found[1]) == name:
            total, j = total + found[0] * size, found[1] + 1
    rest = _below_1000(words, j + bool(total and _at(words, j) == "and"))
    if rest and not (total and not rest[0]):
        total, j = total + rest[0], rest[1]
    return (total, j) if j > i else None


def _decimals(words: Sequence[str], i: int) -> tuple[str, int]:
    """The digits said after "point"."""
    digits, j = "", i
    while len(digits) < 20:
        word = _at(words, j)
        if word in UNITS[:10]:
            digits += str(UNITS.index(word))
        elif word.isascii() and word.isdigit():
            digits += word
        else:
            break
        j += 1
    return digits, j


def read_number(words: Sequence[str], start: int = 0) -> tuple[Decimal, int] | None:
    """The number that begins at `words[start]`, and where it ends. `words` are `Token` texts.

    Number words go up to 999,999,999; digits may say more, so the caller sets its own limit.
    """
    word = _at(words, start)
    if _DIGITS.fullmatch(word):
        value, end = Decimal(word.replace(",", "")), start + 1
        whole = "." not in word
    else:
        found = _whole(words, start)
        value, end = (Decimal(found[0]), found[1]) if found else (Decimal(0), start)
        whole = found is not None
    if _at(words, end) == "point" and (whole or end == start):
        digits, after = _decimals(words, end + 1)
        if digits:
            value, end = Decimal(f"{value:f}.{digits}"), after
    if end == start:
        return None
    if _DIGITS.fullmatch(word):  # "5 million", "2.5 thousand"
        for name, size in (*_SCALES, ("hundred", 100)):
            if _at(words, end) == name:
                return value * size, end + 1
    return value, end


def in_half(time: TimeOfDay, half: str) -> TimeOfDay | None:
    """`time` in the "am", "pm" or "night" half of the day; None if it cannot be in it.

    A time that already says which half is left as it is, or refused when that is the other one.
    """
    hour = time.hour
    if not half:
        return time
    if time.exact:
        wrong = (half == "am" and hour > 12) or (half == "pm" and hour == 0)
        return None if wrong else time
    if half == "am":
        hour %= 12
    elif half == "pm":
        hour = hour % 12 + 12
    else:  # "at night": 12 is midnight, 1 to 4 the small hours
        hour = 0 if hour == 12 else hour if hour < 5 else hour + 12
    return TimeOfDay(hour, time.minute, True)


def _clock(hour: int, minute: int, padded: bool = False) -> TimeOfDay | None:
    if hour > 23 or minute > 59:
        return None
    return TimeOfDay(hour, minute, padded or hour == 0 or hour > 12)


def _hour(words: Sequence[str], i: int) -> tuple[TimeOfDay, int] | None:
    """An hour by itself: "5", "noon"."""
    word = _at(words, i)
    if word in ("noon", "midday"):
        return TimeOfDay(12, 0, True), i + 1
    if word == "midnight":
        return TimeOfDay(0, 0, True), i + 1
    if word in ("a", "an", "hundred", "point"):
        return None
    found = read_number(words, i)
    if not found or found[0] != found[0].to_integral_value() or not 0 <= found[0] <= 23:
        return None
    hour, j = int(found[0]), found[1]
    if _at(words, j) in ("noon", "midnight") and hour == 12:
        return TimeOfDay(12 if words[j] == "noon" else 0, 0, True), j + 1
    return _clock(hour, 0, padded=word.startswith("0")), j


def _past_or_to(words: Sequence[str], i: int) -> tuple[int, int] | None:
    """"half past" and the like: the minutes to add to the hour that follows, and where it follows."""
    j = i + (_at(words, i) == "a" and _at(words, i + 1) == "quarter")
    word = _at(words, j)
    if word == "half":
        minutes, j = 30, j + 1
    elif word == "quarter":
        minutes, j = 15, j + 1
    elif word == "twenty" and _at(words, j + 1) == "five":
        minutes, j = 25, j + 2
    elif word in _PAST_TO:
        minutes, j = _PAST_TO[word], j + 1
    else:
        return None
    j += _at(words, j) == "minutes"
    way = _at(words, j)
    if way == "past":
        return minutes, j + 1
    return (-minutes, j + 1) if way == "to" and minutes != 30 else None


def _minutes(words: Sequence[str], i: int) -> tuple[int, int] | None:
    """The minutes after an hour: "30", "thirty", "oh five"."""
    word = _at(words, i)
    if word in ("oh", "o") and _at(words, i + 1) in UNITS[1:10]:
        return UNITS.index(words[i + 1]), i + 2
    if word.isdigit():
        return (int(word), i + 1) if len(word) == 2 and int(word) < 60 else None
    found = _below_100(words, i)
    return found if found and 10 <= found[0] < 60 else None


def _bare_time(words: Sequence[str], i: int) -> tuple[TimeOfDay | None, int]:
    """The time at `words[i]`, before any "AM" or "in the morning"."""
    word = _at(words, i)
    if match := re.fullmatch(r"([0-9]{1,2})[:.]([0-9]{2})", word):
        return _clock(int(match[1]), int(match[2]), padded=match[1].startswith("0")), i + 1
    if re.fullmatch(r"[0-9]{3,4}", word) and _at(words, i + 1) in ("am", "pm"):
        return _clock(int(word) // 100, int(word) % 100), i + 1
    found = _hour(words, i)
    if not found or not found[0]:
        return None, i
    time, j = found
    if word not in ("noon", "midday", "midnight") and (minutes := _minutes(words, j)):
        time, j = TimeOfDay(time.hour, minutes[0], time.exact), minutes[1]
    return time, j + (_at(words, j) == "o'clock")


def _half_after(words: Sequence[str], i: int) -> tuple[str, int]:
    """"PM", "in the morning" or "at night" after a time."""
    word = _at(words, i)
    if word in ("am", "pm"):
        return word, i + 1
    if word == "in" and _at(words, i + 1) == "the":
        half = {"morning": "am", "afternoon": "pm", "evening": "pm", "night": "night"}.get(_at(words, i + 2))
        if half:
            return half, i + 3
    if word == "at" and _at(words, i + 1) == "night":
        return "night", i + 2
    return "", i


def read_time(words: Sequence[str], start: int = 0) -> tuple[TimeOfDay, int] | None:
    """The time of day that begins at `words[start]`, and where it ends."""
    shift = _past_or_to(words, start)
    if shift and (hour := _hour(words, shift[1])) and hour[0]:
        minutes, (base, end) = shift[0], hour
    else:
        minutes = 0
        base, end = _bare_time(words, start)
        if base is None:
            return None
    half, end = _half_after(words, end)
    if half and 1 <= base.hour <= 12:
        base = TimeOfDay(base.hour, base.minute, False)  # "05:30 PM" is not 5 in the morning
    time = in_half(base, half)
    if time is None:
        return None
    if minutes:
        day = 24 * 60 if time.exact else 12 * 60
        total = ((time.hour if time.exact else time.hour % 12) * 60 + time.minute + minutes) % day
        hour = total // 60
        time = TimeOfDay(hour if time.exact else hour or 12, total % 60, time.exact)
    return time, end
