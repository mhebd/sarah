"""Turn transcribed speech into a command."""

import re
from dataclasses import dataclass
from typing import Literal

WAKE_NAMES = {"sarah", "sara", "serah"}
VERBS = {"open", "launch", "start"}
MOVE_VERBS = {"move", "send", "put"}
WINDOW_VERBS = {
    "close": "close", "quit": "close",
    "minimize": "minimize", "minimise": "minimize",
    "maximize": "maximize", "maximise": "maximize",
    "restore": "restore",
}
ALL_VERBS = VERBS | MOVE_VERBS | WINDOW_VERBS.keys()
# A long command word is often half heard: "maximus". "close" and "quit" are never
# guessed, as closing the wrong thing can lose work.
_VERB_STARTS = {"maxim": "maximize", "minim": "minimize", "resto": "restore"}
# ways of saying "the window in front of me"
THIS_WINDOW = {"this", "it", "this window", "that window", "my window", "current window", "active window", "window", "this app", "that app", "current app", "app"}
# "all windows but Terminal" must never be taken for Terminal
EXCLUDING = {"but", "except", "excluding", "without", "besides", "not", "other", "others"}
OWN_NAMES = WAKE_NAMES | {f"{name}'s" for name in WAKE_NAMES}


@dataclass(frozen=True)
class Parsed:
    kind: Literal["open", "move", "close", "minimize", "maximize", "restore", "only_wake", "other"]
    name: str = ""
    workspace: int | None = None  # counted from 1
    display: Literal["primary", "secondary"] | None = None
    every: bool = False  # all windows of the app


_CARDINALS = "one two three four five six seven eight nine ten".split()
_ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth".split()
_NUMBERS = {word: i for words in (_CARDINALS, _ORDINALS) for i, word in enumerate(words, 1)}
_NUMBERS |= {str(i): i for i in range(1, 11)}
_NUMBERS |= {f"{i}{end}": i for i, end in enumerate("st nd rd th th th th th th th".split(), 1)}
_ORDINAL = "|".join(_ORDINALS + [w for w in _NUMBERS if w[:1].isdigit() and not w.isdigit()])
_NUMBER = "|".join([*_NUMBERS, "to", "too"])  # "workspace two" is often heard as these
_COUNT = "|".join([*_CARDINALS, *map(str, range(1, 11))])
# how "first" and "second" are heard when spoken with a Bangla accent
_HEARD_AS = {"fast": "first", "fist": "first", "shaken": "second", "shakened": "second", "shaking": "second", "chicken": "second"}
_HEARD = "|".join(_HEARD_AS)
_SPACE = "(?:workspace|work space)"
# a "2" before a number is "to", unless it is itself the number of a workspace or display
_TWO_FOR_TO = (
    "".join(f"(?<!{word} )" for word in ("workspace", "work space", "number", "display", "screen", "monitor"))
    + f"2(?= (?:{_ORDINAL}|{_COUNT}|{_HEARD}) )"
)
# one "on the second workspace" or "secondary display" at the end of what was said
_PLACE = re.compile(
    rf"(?:^| )(?:and )?(?:(?P<prep>on|to|onto|in|into|at|of|{_TWO_FOR_TO}) )?(?:(?:the|my) )?(?:"
    rf"(?P<nth>{_ORDINAL}) {_SPACE}"
    rf"|{_SPACE} (?:number )?(?P<number>{_NUMBER})"
    r"|(?P<which>primary|main|first|1st|secondary|second|2nd|external|other) (?:display|screen|monitor)"
    r"|(?:display|screen|monitor) (?:number )?(?P<which_number>one|two|1|2)"
    # only after "on", "to" and the like: without one, these words are part of a name
    rf"|(?(prep)(?:(?P<count>{_COUNT}|{_HEARD}) {_SPACE}|(?P<heard>{_HEARD}) (?:display|screen|monitor))|(?!))"
    r")$"
)


def _words(text: str) -> list[str]:
    return re.sub(r"[^\w']+", " ", text.casefold().replace("’", "'")).split()


def has_wake_name(text: str) -> bool:
    return any(word in WAKE_NAMES for word in _words(text))


def _verb(word: str) -> str:
    return next((verb for start, verb in _VERB_STARTS.items() if word.startswith(start)), word)


def _request(words: list[str]) -> str:
    return re.sub(r"^(please |can you |could you )+", "", " ".join(words))


def is_settings_request(name: str) -> bool:
    """Whether the app asked for is SARAH's own settings window."""
    words = name.split()
    return len(words) == 2 and words[0] in OWN_NAMES and words[1] in ("settings", "setting")


def clean_name(name: str) -> str:
    """An app name without the words people add around it."""
    return " ".join(re.sub(r"\b(please|the|for me)\b", " ", name).split())


def _split_place(said: str, opening: bool = False) -> tuple[str, int | None, str | None]:
    """The app name, then the workspace and display asked for at the end."""
    said = re.sub(r"( please| for me)+$", "", said)
    rest, workspace, display, led = said, None, None, False
    while match := _PLACE.search(rest):
        if which := match["which"] or match["which_number"] or match["heard"]:
            which = _HEARD_AS.get(which, which)
            display = "primary" if which in ("primary", "main", "first", "1st", "one", "1") else "secondary"
        else:
            word = match["nth"] or match["number"] or match["count"]
            workspace = _NUMBERS.get(_HEARD_AS.get(word, word), 2)  # "to" and "too" stand for two
        rest = rest[: match.start()]
        # no one says "open to", so there a "2" belongs to the name, as in "portal 2"
        led = match["prep"] is not None and not (opening and match["prep"] == "2")
    # without "on" or "to" it is part of a name, such as "google workspace one"
    return (rest, workspace, display) if led else (said, None, None)


def _window_action(kind: str, name: str) -> Parsed:
    """`name` is what was said after "close" and the like."""
    if EXCLUDING & set(name.split()):
        return Parsed("other")
    said_all = re.match(r"all\b(?: of\b)?(?: windows\b)?(?: (?:of|in|from)\b)? ?", name)
    if said_all:
        name = name[said_all.end() :]
    if name not in THIS_WINDOW:
        name = re.sub(r" windows?$", "", name)
    # "close all windows" names no app: too much to close on a guess
    if not name or (said_all and name in THIS_WINDOW | {"windows", "apps", "these", "those", "my", "open"}):
        return Parsed("other")
    return Parsed(kind, name, every=bool(said_all))


def parse(text: str) -> Parsed:
    words = _words(text)
    heard_name = [i for i, word in enumerate(words) if word in WAKE_NAMES]
    if heard_name:
        # the last name that a command follows: "Sarah open Sarah Settings" has two
        start = next(
            (i for i in reversed(heard_name) if _verb(_request(words[i + 1 :]).partition(" ")[0]) in ALL_VERBS),
            heard_name[-1],
        )
        words = words[start + 1 :]
    rest = _request(words)
    if rest in ("", "hey"):
        return Parsed("only_wake")
    verb, _, said = rest.partition(" ")
    verb = _verb(verb)
    name, workspace, display = _split_place(said, opening=verb in VERBS)
    if verb in MOVE_VERBS:
        # "move the first workspace": when a place is all there is, a "to" was lost
        over, *place = _split_place(f"to {said}")
        if not over:
            name, (workspace, display) = "", place
    name = clean_name(name)
    if verb in MOVE_VERBS and name not in THIS_WINDOW:
        name = name.removesuffix(" window")  # "move the Chrome window"
    if verb in VERBS and name:
        return Parsed("open", name, workspace, display)
    if verb in MOVE_VERBS and (workspace or display):
        # "move to first workspace" names no window: the one in use is meant
        return Parsed("move", name or "this window", workspace, display)
    # with a place it is not a command: ignoring the place could close the wrong window
    if verb in WINDOW_VERBS and not (workspace or display) and rest != "quit it":  # said to people too
        return _window_action(WINDOW_VERBS[verb], name)
    return Parsed("other")
