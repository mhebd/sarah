"""The calculator: a small parser of its own, so that nothing said is ever evaluated as code."""

from decimal import ROUND_HALF_UP, Decimal, localcontext
from fractions import Fraction
from math import isqrt

from sarah.numbers import read_number, tokens

LONGEST = 200  # characters; a sum said aloud is far shorter
LARGEST_SAID = 999_999_999
LARGEST_RESULT = 10**15
_MOST_BITS = 2000  # of a fraction on the way, so that squaring over and over stops
_TOO_BIG = "That number is too big"
_BY_ZERO = "You can't divide by zero"
_NEGATIVE_ROOT = "You can't take the square root of a negative number"

# each opening, filler and sign as the words it may be written with
_OPENINGS = [o.split() for o in ("what is", "what's", "whats", "how much is", "calculate", "tell me")]
_FILLERS = [o.split() for o in ("please", "can you", "could you", "hey")]
_ENDINGS = [o.split() for o in ("for me", "please", "is equal to", "equals to", "equal to", "equals")]
_ADD = {("plus",): "plus", ("+",): "plus", ("minus",): "minus", ("-",): "minus", ("−",): "minus", ("–",): "minus"}
_MULTIPLY = {
    ("times",): "times", ("into",): "times", ("x",): "times", ("×",): "times", ("*",): "times", ("multiplied", "by"): "times",
    ("divided", "by"): "divided by", ("/",): "divided by", ("÷",): "divided by",
}
_NEGATIVE = {("minus",): "minus", ("negative",): "minus", ("-",): "minus", ("−",): "minus"}
_ROOT = {("square", "root", "of"): "", ("the", "square", "root", "of"): "", ("√",): ""}
_POWERS = {("squared",): ("squared", 2), ("²",): ("squared", 2), ("cubed",): ("cubed", 3), ("³",): ("cubed", 3)}
_PERCENT_OF = {("percent", "of"): "", ("per", "cent", "of"): "", ("%", "of"): ""}

# a value is a Fraction, or the reply that says why there is none
Value = Fraction | str


class _NotASum(Exception):
    pass


def _sized(value: Fraction) -> Value:
    bits = max(value.numerator.bit_length(), value.denominator.bit_length())
    return _TOO_BIG if bits > _MOST_BITS else value


def _apply(left: Value, sign: str, right: Value) -> Value:
    if isinstance(left, str):
        return left
    if isinstance(right, str):
        return right
    if sign == "divided by":
        return _sized(left / right) if right else _BY_ZERO
    if sign == "times":
        return _sized(left * right)
    return _sized(left + right if sign == "plus" else left - right)


def _root(value: Value) -> Value:
    if isinstance(value, str):
        return value
    if value < 0:
        return _NEGATIVE_ROOT
    top, bottom = isqrt(value.numerator), isqrt(value.denominator)
    if top * top == value.numerator and bottom * bottom == value.denominator:
        return Fraction(top, bottom)
    with localcontext() as context:
        context.prec = 40
        near = (Decimal(value.numerator) / Decimal(value.denominator)).sqrt()
    return Fraction(near).limit_denominator(10**15)


class _Sum:
    """Reads the words once from left to right, working out the value and how to say it."""

    def __init__(self, words: list[str]):
        self.words, self.at = words, 0
        self.said: list[str] = []
        self.operations = 0

    def take(self, signs: dict):
        """What the sign that comes next stands for, having stepped over it."""
        for sign, meant in signs.items():
            if self.words[self.at : self.at + len(sign)] == list(sign):
                self.at += len(sign)
                return meant
        return None

    def whole(self) -> Value:
        value = self.terms()
        if self.at != len(self.words) or not self.operations:
            raise _NotASum
        return value

    def terms(self) -> Value:
        value = self.factors()
        while sign := self.take(_ADD):
            self.said.append(sign)
            self.operations += 1
            value = _apply(value, sign, self.factors())
        return value

    def factors(self) -> Value:
        value = self.factor()
        while sign := self.take(_MULTIPLY):
            self.said.append(sign)
            self.operations += 1
            value = _apply(value, sign, self.factor())
        return value

    def factor(self) -> Value:
        if self.take(_NEGATIVE):
            self.said.append("minus")
            return _apply(Fraction(0), "minus", self.factor())
        if self.take(_ROOT) is not None:
            self.said.append("square root of")
            self.operations += 1
            return _root(self.factor())
        found = read_number(self.words, self.at)
        if not found:
            raise _NotASum
        number, self.at = found
        self.said.append(_plain(number))
        value: Value = Fraction(number) if number <= LARGEST_SAID else _TOO_BIG
        if self.take(_PERCENT_OF) is not None:  # "15 percent of" takes in what follows it
            self.said.append("percent of")
            self.operations += 1
            return _apply(_apply(value, "divided by", Fraction(100)), "times", self.factor())
        while power := self.take(_POWERS):
            name, times = power
            self.said.append(name)
            self.operations += 1
            base = value
            for _ in range(times - 1):
                value = _apply(value, "times", base)
        return value


def _plain(number: Decimal) -> str:
    text = f"{number:f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _rounded(value: Fraction) -> str:
    """At most four decimals."""
    with localcontext() as context:
        context.prec = 40
        near = Decimal(value.numerator) / Decimal(value.denominator)
        near = near.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    return _plain(near) if near else "0"


def _asked(words: list[str]) -> list[str]:
    """The words of the sum itself, without "what is", "please", "equals" and the like."""
    def drop(phrases: list[list[str]]) -> bool:
        nonlocal words
        for phrase in phrases:
            if words[: len(phrase)] == phrase:
                words = words[len(phrase) :]
                return True
        return False

    signs = {",", ".", "?", "!", ":", "="}
    while words and (words[0] in signs and words.pop(0) or drop(_FILLERS)):
        pass
    drop(_OPENINGS)
    while words:
        if words[-1] in signs:
            words.pop()
        elif ending := next((e for e in _ENDINGS if words[-len(e) :] == e), None):
            del words[-len(ending) :]
        else:
            break
    return words


def answer(text: str) -> str | None:
    """The reply to a sum said after "Sarah", or None when it is not one."""
    if len(text) > LONGEST:
        return None
    parsed = _Sum(_asked([token.text for token in tokens(text)]))
    try:
        value = parsed.whole()
    except _NotASum:
        return None
    if isinstance(value, str):
        return value
    if abs(value) > LARGEST_RESULT:
        return _TOO_BIG
    said = " ".join(parsed.said)
    return f"{said[0].upper()}{said[1:]} is {_rounded(value)}"
