import time

import pytest

from sarah.sums import answer


@pytest.mark.parametrize(
    "said, reply",
    [
        ("what is 15 percent of 2400", "15 percent of 2400 is 360"),
        ("What's 12 times 8?", "12 times 8 is 96"),
        ("how much is 100 divided by 4", "100 divided by 4 is 25"),
        ("Calculate 25 plus 17 minus 3.", "25 plus 17 minus 3 is 39"),
        ("what is the square root of 144", "Square root of 144 is 12"),
        ("square root of 144", "Square root of 144 is 12"),
        ("5 squared", "5 squared is 25"),
        ("what is 3 cubed", "3 cubed is 27"),
        ("what is 2 + 3 × 4", "2 plus 3 times 4 is 14"),
        ("what is 10 - 6 / 2", "10 minus 6 divided by 2 is 7"),
        ("what is 12x8", "12 times 8 is 96"),
        ("what is 12 X 8", "12 times 8 is 96"),
        ("what is 7 * 6", "7 times 6 is 42"),
        ("what is 9 ÷ 2", "9 divided by 2 is 4.5"),
        ("what is 6 multiplied by 7", "6 times 7 is 42"),
        ("what is 15% of 2,400", "15 percent of 2400 is 360"),
        ("what is 15 per cent of 2400", "15 percent of 2400 is 360"),
        ("what's twenty-five plus one hundred and five", "25 plus 105 is 130"),
        ("what is three point five times two", "3.5 times 2 is 7"),
        ("what is 0.1 plus 0.2", "0.1 plus 0.2 is 0.3"),
        ("what is 10 divided by 3", "10 divided by 3 is 3.3333"),
        ("what is 2 divided by 3", "2 divided by 3 is 0.6667"),
        ("what is 3 minus 10", "3 minus 10 is -7"),
        ("what is minus 5 plus 2", "Minus 5 plus 2 is -3"),
        ("what is 5 + -3", "5 plus minus 3 is 2"),
        ("what is 0 minus 0.00001", "0 minus 0.00001 is 0"),
        ("square root of 2", "Square root of 2 is 1.4142"),
        ("what is √16 plus 9", "Square root of 16 plus 9 is 13"),
        ("square root of 2 squared", "Square root of 2 squared is 2"),
        ("square root of 2 times square root of 2", "Square root of 2 times square root of 2 is 2"),
        ("what is 5²", "5 squared is 25"),
        ("what is 50 percent of 20 percent of 100", "50 percent of 20 percent of 100 is 10"),
        ("what is 6 divided by 50 percent of 10", "6 divided by 50 percent of 10 is 1.2"),
        (", what is 2 plus 2?", "2 plus 2 is 4"),
        ("can you please calculate 2 plus 2 please", "2 plus 2 is 4"),
        ("what is 1000000 times 1000000000", "That number is too big"),
        ("what is 12 into 8", "12 times 8 is 96"),
        ("12 into 8 plus 4", "12 times 8 plus 4 is 100"),
        ("what is 5 plus 3 equals", "5 plus 3 is 8"),
        ("what is 5 plus 3 equals?", "5 plus 3 is 8"),
        ("how much is 2 plus 2 equal to", "2 plus 2 is 4"),
        ("what is 12 into 8 equals to", "12 times 8 is 96"),
        ("calculate 9 minus 4 is equal to.", "9 minus 4 is 5"),
    ],
)
def test_sums(said, reply):
    assert answer(said) == reply


def test_the_largest_that_is_said():
    assert answer("what is 999999999 times 1000000") == "999999999 times 1000000 is 999999999000000"
    assert answer("what is 100000 squared times 100000") == "100000 squared times 100000 is 1000000000000000"
    assert answer("what is 100000 squared times 100000 plus 1") == "That number is too big"
    assert answer("what is 1000000000 plus 1") == "That number is too big"


@pytest.mark.parametrize(
    "said",
    ["what is 5 divided by 0", "what is 5 / (0)", "calculate 1 divided by 0 plus 2", "what is 1 divided by 2 minus 2"],
)
def test_dividing_by_zero(said):
    expected = {"what is 5 / (0)": None, "what is 1 divided by 2 minus 2": "1 divided by 2 minus 2 is -1.5"}
    assert answer(said) == expected.get(said, "You can't divide by zero")


def test_the_square_root_of_less_than_nothing():
    assert answer("square root of minus 4") == "You can't take the square root of a negative number"


@pytest.mark.parametrize(
    "said",
    [
        "", "what is", "what is 5", "what's the time", "what time is it", "what is your name", "what is 5 plus",
        "what is plus 5", "what is 5 plus apples", "what is 5 divided by 0 apples", "what is 15 percent",
        "what is 200 plus 10 percent", "what is 5 6", "what is 5:30", "open 24/7", "set a 5 minute timer",
        "volume 30", "what is minus 5", "what is 2 to the power of 100", "calculate", "what is 1,2 plus 3",
        "remind me in 5 minutes", "what is square root", "5 and 3", "what is a plus b", "what is 5 equals", "equal to",
        "what is 5 plus equals 3", "turn 5 into a file",
    ],
)
def test_not_a_sum(said):
    assert answer(said) is None


@pytest.mark.parametrize(
    "said",
    [
        "what is 1" + " plus 1" * 10_000,
        "what is " + "square root of " * 2000 + "4",
        "what is " + "minus " * 5000 + "4",
        "what is 9" + " squared" * 30,
        "what is " + "9" * 100_000 + " squared",
        "what is 0.000001" + " squared" * 30,
    ],
)
def test_any_input_is_quick(said):
    began = time.monotonic()
    answer(said)
    assert time.monotonic() - began < 0.5


def test_long_input_is_refused():
    assert answer("what is 1" + " plus 1" * 100) is None


def test_squaring_over_and_over_stops():
    assert answer("what is 9" + " squared" * 20) == "That number is too big"
