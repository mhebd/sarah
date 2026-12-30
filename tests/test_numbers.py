from decimal import Decimal

import pytest

from sarah.numbers import TimeOfDay, in_half, read_number, read_time, tokens


def words(text):
    return [token.text for token in tokens(text)]


@pytest.mark.parametrize(
    "said, split",
    [
        ("What's 12x8?", ["what's", "12", "x", "8", "?"]),
        ("2,400 + 3.5", ["2,400", "+", "3.5"]),
        ("twenty-five minus 5-3", ["twenty", "five", "minus", "5", "-", "3"]),
        ("at 5.30 p.m.", ["at", "5.30", "pm"]),
        ("5 A.M", ["5", "am"]),
        ("17:30 and 5PM.", ["17:30", "and", "5", "pm", "."]),
        ("what’s up", ["what's", "up"]),
        ("a mango", ["a", "mango"]),
        ("1,2345", ["1", ",", "2345"]),
    ],
)
def test_tokens(said, split):
    assert words(said) == split


def test_a_token_knows_where_it_stood():
    said = "Call Rahim at 5 P.M."

    assert [said[token.start : token.end] for token in tokens(said)] == ["Call", "Rahim", "at", "5", "P.M."]


@pytest.mark.parametrize(
    "said, value",
    [
        ("0", "0"), ("2400", "2400"), ("2,400", "2400"), ("3.5", "3.5"), (".5", "0.5"),
        ("zero", "0"), ("seven", "7"), ("nineteen", "19"), ("twenty", "20"), ("twenty-five", "25"),
        ("a hundred", "100"), ("hundred", "100"), ("one hundred and five", "105"), ("fifteen hundred", "1500"),
        ("twenty five hundred", "2500"), ("a thousand", "1000"), ("two thousand four hundred", "2400"),
        ("one hundred thousand", "100000"), ("a million", "1000000"), ("two million and one", "2000001"),
        ("nine hundred ninety nine million nine hundred and ninety nine thousand nine hundred ninety nine",
         "999999999"),
        ("three point five", "3.5"), ("point two five", "0.25"), ("3 point 14", "3.14"),
        ("5 million", "5000000"), ("2.5 thousand", "2500"),
    ],
)
def test_numbers(said, value):
    split = words(said)

    assert read_number(split) == (Decimal(value), len(split))


@pytest.mark.parametrize("said", ["", "a", "an apple", "and", "point", "milk", "a point", "million"])
def test_no_number(said):
    assert read_number(words(said)) is None


@pytest.mark.parametrize(
    "said, value, end",
    [("5 and 3", "5", 1), ("five thirty", "5", 1), ("a hundred and milk", "100", 2), ("two point", "2", 1),
     ("twenty zero", "20", 1)],
)
def test_a_number_stops_where_it_ends(said, value, end):
    assert read_number(words(said)) == (Decimal(value), end)


def test_it_can_start_in_the_middle():
    assert read_number(words("in twenty minutes"), 1) == (Decimal(20), 2)
    assert read_number(words("in"), 5) is None


def test_long_input_is_cheap():
    assert read_number(["9" * 5000, "million"]) is not None
    assert read_number(["hundred"] * 5000) == (Decimal(100), 1)


def time(said):
    split = words(said)
    found = read_time(split)
    assert found is None or found[1] == len(split), f"only {split[: found[1]]} of {said!r} was read"
    return found and (found[0].hour, found[0].minute, found[0].exact)


@pytest.mark.parametrize(
    "said, hour, minute",
    [
        ("5", 5, 0), ("five", 5, 0), ("12", 12, 0), ("5 o'clock", 5, 0), ("5:30", 5, 30), ("5.30", 5, 30),
        ("5 30", 5, 30), ("five thirty", 5, 30), ("five fifteen", 5, 15), ("five oh five", 5, 5), ("5 05", 5, 5),
        ("eleven forty five", 11, 45), ("half past five", 5, 30), ("quarter past 5", 5, 15),
        ("a quarter past five", 5, 15), ("quarter to five", 4, 45), ("quarter to 1", 12, 45),
        ("ten past five", 5, 10), ("twenty five to six", 5, 35), ("5 minutes to 6", 5, 55),
        ("half past 12", 12, 30),
    ],
)
def test_a_time_that_may_be_morning_or_evening(said, hour, minute):
    assert time(said) == (hour, minute, False)


@pytest.mark.parametrize(
    "said, hour, minute",
    [
        ("5 PM", 17, 0), ("5 a.m.", 5, 0), ("5.30 p.m.", 17, 30), ("five thirty pm", 17, 30), ("530 pm", 17, 30),
        ("12 AM", 0, 0), ("12 PM", 12, 0), ("noon", 12, 0), ("12 noon", 12, 0), ("midnight", 0, 0),
        ("12 midnight", 0, 0), ("17:30", 17, 30), ("17", 17, 0), ("0:15", 0, 15), ("09:00", 9, 0),
        ("17:30 pm", 17, 30), ("9 in the morning", 9, 0), ("5 in the evening", 17, 0),
        ("3 in the afternoon", 15, 0), ("10 at night", 22, 0), ("12 at night", 0, 0), ("2 at night", 2, 0),
        ("half past 5 pm", 17, 30), ("quarter to midnight", 23, 45), ("half past noon", 12, 30),
        ("quarter to 12 am", 23, 45), ("05:30 pm", 17, 30),
    ],
)
def test_a_time_that_says_which(said, hour, minute):
    assert time(said) == (hour, minute, True)


@pytest.mark.parametrize("said", ["", "25", "5:75", "13 am", "0 pm", "milk", "a hundred", "five thousand", "5.3"])
def test_no_time(said):
    assert time(said) is None


@pytest.mark.parametrize(
    "said, end",
    [("5 to call", 1), ("5 2 eggs", 1), ("5 minutes", 1), ("10 in 2 days", 1), ("5 a mango", 1)],
)
def test_a_time_stops_where_it_ends(said, end):
    assert read_time(words(said))[1] == end


def test_a_part_of_the_day_given_first():
    assert in_half(TimeOfDay(9, 0, False), "night") == TimeOfDay(21, 0, True)
    assert in_half(TimeOfDay(12, 0, False), "am") == TimeOfDay(0, 0, True)
    assert in_half(TimeOfDay(5, 0, True), "pm") == TimeOfDay(5, 0, True)  # what was said with the time wins
    assert in_half(TimeOfDay(5, 0, False), "") == TimeOfDay(5, 0, False)
