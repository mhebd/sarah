"""Guess the command meant when the recogniser wrote the words wrongly, by how they sound.

guess() compares what was heard with the commands SARAH could be given. It returns the closest as
text: sure when clearly right, not sure when only alike, None otherwise. Pure: no files, no desktop.
"""

import functools
import re
from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

from sarah.apps import can_be_heard
from sarah.intent import Parsed, parse

# how alike two sounds are: 1 is the same, 0 is nothing alike (tuned on misheard commands in computer voices, 2026-12-31)
SURE_LIKE = 0.80  # a guess must be this alike to be carried out at once
SHORT_SURE_LIKE = 0.90  # one or two words are short, so a guess of them must be closer still
SURE_GAP = 0.06  # and clearly ahead of the next command that means something else
ASK_LIKE = 0.68  # alike enough to ask "Did you mean ...?"
ASK_GAP = 0.03
NAME_LIKE = 0.60  # the app, site or folder named must sound like the words heard too
SURE_NAME_LIKE = 0.75  # and for a guess to be carried out, closer still: "the turn" is not "Terminal"
VERB_LIKE = 0.60  # each longer word of the command must sound like a word heard, or two joined
FORBIDDEN_LIKE = 0.75  # a first word this alike to a dangerous word means no guess at all
NAMES_KEPT = 8  # the apps, sites and folders whose commands are compared in full
MAX_WORDS = 10  # the longest command is about this many words; a longer phrase is talk
CACHE_SIZE = 1024  # the most texts kept between calls

# a first word like one of these means no guess: closing, locking, muting, notes and timers are never guessed
FORBIDDEN_FIRST = (
    "close", "quit", "exit", "lock", "mute", "cancel", "delete", "stop", "remove",
    "remind", "reminder", "timer", "note",
)
# the kinds a guess may be; volume and brightness only as one step up or down, never a number
ALLOWED_KINDS = frozenset({
    "open", "move", "maximize", "minimize", "restore", "shrink", "desktop", "switch", "tile", "workspace",
    "volume", "media", "brightness", "dark_mode", "quiet", "wifi", "bluetooth", "screenshot", "time", "date",
    "battery", "disk", "memory", "computer", "timer_left", "reminders", "open_notes",
})
RADIO_KINDS = ("wifi", "bluetooth")  # switching these is only ever asked, never carried out
_FILLERS = {"the", "a", "an", "my", "please"}  # words that add nothing to a command's sound

_WINDOW = (
    "minimize {}", "maximize {}", "restore {}", "make {} smaller", "make {} bigger", "put {} on the left",
    "put {} on the right", "move {} to first workspace", "move {} to second workspace",
    "move {} to third workspace", "move {} to primary display", "move {} to secondary display",
)
_APP = (
    "open {}", "launch {}", "start {}", "switch to {}", "open {} on first workspace",
    "open {} on second workspace", "open {} on third workspace", "open {} on secondary display", *_WINDOW,
)
_FIXED = (
    "show desktop", "minimize all windows", "volume up", "volume down", "increase volume", "decrease volume",
    "play", "pause", "resume", "next song", "previous song", "next video", "brightness up", "brightness down",
    "dark mode on", "dark mode off", "light mode on", "do not disturb on", "do not disturb off",
    "take a screenshot", "what time is it", "what's the date", "battery", "how much space is left",
    "how much memory is used", "computer status", "how much time is left", "what are my reminders",
    "open my notes", "open SARAH Settings", "go to first workspace", "go to second workspace",
    "go to third workspace", "go to fourth workspace", "go to next workspace", "go to previous workspace",
    "turn on Wi-Fi", "turn off Wi-Fi", "turn on Bluetooth", "turn off Bluetooth",
    # other wordings of the same commands
    "play music", "pause music", "play video", "pause video", "what is the time", "tell me the time",
    "what is today's date", "what day is it", "battery level", "how much battery is left", "how much RAM is free",
    "how much RAM is used", "how much memory is free", "memory usage", "how much space is free",
    "how much disk space is left", "disk space", "storage", "PC status", "how is my PC",
    "make this window full screen", "move this window to primary display",
)
# consonants heard alike, and the spellings heard alike; h, w and y are dropped
_DIGRAPHS = (
    ("tch", "ch"), ("sch", "sk"), ("ph", "f"), ("sh", "s"), ("ch", "s"), ("th", "t"), ("ck", "k"), ("wh", "w"),
    ("qu", "k"), ("ng", "n"), ("gh", ""), ("kn", "n"), ("wr", "r"), ("ee", "i"), ("ea", "i"), ("oo", "u"),
    ("ou", "u"), ("ow", "u"), ("ai", "e"), ("ay", "e"), ("ie", "i"),
)
_CODE = {**dict.fromkeys("bpvf", "B"), **dict.fromkeys("dt", "D"), **dict.fromkeys("gkcq", "K"),
         **dict.fromkeys("szx", "S"), **dict.fromkeys("mn", "M"), **dict.fromkeys("lr", "R"), "j": "J",
         "h": "", "w": "", "y": ""}


@dataclass(frozen=True)
class Guess:
    said: str  # a command as text, without her name, e.g. "maximize Terminal"
    sure: bool  # True: carry it out at once; False: ask first


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.casefold().replace("’", "'").replace("'", ""))


@functools.lru_cache(maxsize=CACHE_SIZE)
def _sound(word: str) -> str:
    """A rough key of how a word sounds, coarse enough for a Bangla accent."""
    for old, new in _DIGRAPHS:
        word = word.replace(old, new)
    word = re.sub(r"c(?=[eiy])", "s", word)
    keys = []
    for i, char in enumerate(word):
        if char in "aeiou":
            if i == 0:
                keys.append("a")  # only the first vowel is kept
        else:
            keys.append(_CODE.get(char, char))
    return re.sub(r"(.)\1+", r"\1", "".join(keys))


@functools.lru_cache(maxsize=CACHE_SIZE)
def _form(text: str) -> tuple[str, str]:
    """The words without small ones, as they are spelt and as they sound."""
    words = [word for word in _words(text) if word not in _FILLERS]
    return " ".join(words), " ".join(_sound(word) for word in words)


@functools.lru_cache(maxsize=CACHE_SIZE)
def _pairs(text: str) -> frozenset[str]:
    """The pairs of letters that follow each other in the words of the text."""
    return frozenset(word[i:i + 2] for word in _words(text) for i in range(len(word) - 1))


def _likeness(heard: tuple[str, str], said: tuple[str, str]) -> float:
    """How alike two forms are, by their spelling and by their sound."""
    return sum(0.5 * SequenceMatcher(None, a, b, autojunk=False).ratio() for a, b in zip(heard, said))


def _alike(word: str, other: str) -> float:
    return _likeness((word, _sound(word)), (other, _sound(other)))


@functools.lru_cache(maxsize=CACHE_SIZE)
def _parsed(text: str) -> Parsed:
    return parse("Sarah " + text)


def _harmless(text: str) -> bool:
    """Whether the command is one a guess may carry out: no close, lock, note, number or mute."""
    found = _parsed(text)
    if found.kind in ("volume", "brightness"):  # one step up or down, never a number or a mute
        return found.option in ("up", "down") and found.amount is None
    return found.kind in ALLOWED_KINDS and found.amount is None


def _names(apps: Sequence[str], websites: Sequence[str], folders: Sequence[str]) -> list[tuple[str, tuple[str, ...]]]:
    """Each name commands are made with, and its templates. Names with non-Latin letters are left out."""
    names = [(app, _APP) for app in apps] + [(site, ("open {}",)) for site in websites]
    names += [(folder, ("open {} folder",)) for folder in folders] + [("this window", _WINDOW)]
    return [(name, templates) for name, templates in names if name.strip() and can_be_heard(name)]


def _name_likes(names: Sequence[tuple[str, tuple[str, ...]]], heard: list[str]) -> dict[str, float]:
    """How alike each name is to the words heard, in the best run as long as the name.

    A name sharing no pair of letters with the words heard is skipped: comparing it would be slow for nothing.
    """
    said = {pair for word in heard for pair in _pairs(word)}
    runs: dict[int, list[tuple[str, str]]] = {}
    likes = {}
    for name, _ in names:
        if not said & _pairs(name):
            likes[name] = 0.0
            continue
        size = max(1, len(_words(name)))
        if size not in runs:
            runs[size] = [_form(" ".join(heard[i:i + size])) for i in range(max(1, len(heard) - size + 1))]
        likes[name] = max(_likeness(run, _form(name)) for run in runs[size])
    return likes


def _options(
    fixed: Sequence[str], named: Sequence[tuple[str, tuple[str, ...]]]
) -> list[tuple[str, str, tuple[str, ...]]]:
    """Each command with its name ("" if none) and the words of its verb, which must be heard."""
    options = [(text, "", tuple(_words(text.replace("Wi-Fi", "wifi")))) for text in fixed]
    for name, templates in named:
        options += [(t.format(name), name, tuple(_words(t.replace("{}", "")))) for t in templates]
    return options


def _verb_heard(verb: tuple[str, ...], heard: list[str]) -> bool:
    """Whether each longer word of the verb is alike to a word heard, or to two heard words joined."""
    heard_words = heard + [a + b for a, b in zip(heard, heard[1:])]
    return all(
        any(_alike(word, said) >= VERB_LIKE for said in heard_words)
        for word in verb if len(word) > 2 and word not in _FILLERS
    )


def guess(heard: str, apps: Sequence[str], websites: Sequence[str] = (), folders: Sequence[str] = ()) -> Guess | None:
    """The command meant by what was heard (the words after her name), or None when it is not clear."""
    words = _words(heard)
    if not 0 < len(words) <= MAX_WORDS or any(_alike(words[0], bad) >= FORBIDDEN_LIKE for bad in FORBIDDEN_FIRST):
        return None
    names = _names(apps, websites, folders)
    likes = _name_likes(names, words)
    named = sorted((item for item in names if likes[item[0]] >= NAME_LIKE), key=lambda item: -likes[item[0]])
    heard_form = _form(" ".join(words))
    ranked = sorted(
        (
            (_likeness(heard_form, _form(text)), text, name, verb)
            for text, name, verb in _options(_FIXED, named[:NAMES_KEPT])
        ),
        key=lambda item: (-item[0], item[1]),
    )
    allowed = (item for item in ranked if _harmless(item[1]))  # parsed only as far as needed
    best_like, best, name, verb = next(allowed, (0.0, "", "", ()))
    if not best:
        return None
    rival = next((item[0] for item in allowed if _parsed(item[1]) != _parsed(best)), 0.0)  # what means otherwise
    gap = best_like - rival
    if best_like < ASK_LIKE or gap < ASK_GAP or not _verb_heard(verb, words):
        return None
    sure = (
        best_like >= (SHORT_SURE_LIKE if len(words) <= 2 else SURE_LIKE)
        and gap >= SURE_GAP
        and (not name or likes[name] >= SURE_NAME_LIKE)
        and _parsed(best).kind not in RADIO_KINDS
    )
    return Guess(best, sure)
