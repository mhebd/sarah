"""Turn transcribed speech into a command."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from sarah.notes import note_text
from sarah.numbers import TENS, UNITS
from sarah.reminders import asks_for_reminder
from sarah.sums import answer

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
# said to people, never a place to switch to
NOT_APPS = {"bed", "sleep", "hell", "work", "school"}
# "all windows but Terminal" must never be taken for Terminal
EXCLUDING = {"but", "except", "excluding", "without", "besides", "not", "other", "others"}
OWN_NAMES = WAKE_NAMES | {f"{name}'s" for name in WAKE_NAMES}


@dataclass(frozen=True)
class Parsed:
    kind: Literal[
        "open", "move", "close", "minimize", "maximize", "restore", "shrink", "desktop", "switch", "tile", "workspace",
        "volume", "media", "brightness", "dark_mode", "quiet", "wifi", "bluetooth", "screenshot", "lock",
        "time", "date", "battery", "disk", "memory", "computer", "timer", "cancel_timer", "timer_left",
        "note", "open_notes", "reminder", "reminders", "cancel_reminders", "sum", "only_wake", "other",
    ]
    name: str = ""  # an app, or the text of a note
    workspace: int | None = None  # counted from 1
    display: Literal["primary", "secondary"] | None = None
    every: bool = False  # all windows of the app
    option: str = ""  # such as "up", "left" or "next"; "go" for a switch asked as "go to"
    amount: int | None = None  # percent, or for a timer seconds
    said: str = ""  # for a sum or a reminder: what was said, with its capitals and signs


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
# what the recogniser makes of other commands, mostly in a Bangla voice. Each is put right only
# in its own place, where nothing else fits, and never for close, lock or mute
_END = "(?=(?: please| for me)*$)"
_SOUND_ALIKES = [
    (re.compile(f"^{pattern}"), meant)
    for pattern, meant in (
        (rf"make this window solar{_END}", "make this window smaller"),
        (rf"brighten(?:ish)?(?: (?:this|is|us))? down{_END}", "brightness down"),
        (rf"(?:hot|good|hold) time is (?:it|hit){_END}", "what time is it"),
        (r"set (?:our|art|r)(?= timer )", "set a"),
        (rf"take our(?= screen ?shot{_END})", "take a"),
        (rf"open (?:down modes|downer's) folder{_END}", "open downloads folder"),
    )
]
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


_NUM = rf"(?:\d+|(?:(?:a|one) )?hundred|(?:{'|'.join(TENS)})(?: (?:{'|'.join(UNITS[1:10])}))?|{'|'.join(UNITS)})"
_TIME_UNITS = {"hour": 3600, "minute": 60, "second": 1}
_SPAN = rf"(?:half (?:(?:a|an) )?(?:hour|minute)|(?:{_NUM}|a|an) (?:hour|minute|second)s?)"
_DURATION = rf"(?P<duration>{_SPAN}(?: (?:and )?{_SPAN})*)"
_LEVEL = "(?P<what>volume|brightness)"
_DARK = "dark ?mode"
_DND = "(?:do not|don't|dont) disturb"
_WIFI = "wi ?fi"  # "Wi-Fi" is heard as "wi fi" once the hyphen is gone
_BLUETOOTH = "blue ?tooth"
_CANCEL = "(?:cancel|delete|remove|clear)"
_DISK = r"(?:(?:dis[ck]|storage) space|space|storage|dis[ck] storage)"
_RAM = "(?:memory|ram|r a m)"
_PC = "(?:computer|pc|p c)"
_HOW_FULL = r"(?: is|'s)?(?: being)? (?:left|free|used)"  # after "how much ..."
_SAME_OPTION = {"increase": "up", "decrease": "down", "resume": "play", "stop": "pause", "un mute": "unmute"}

# Whole commands that name no app, without "the", "my" and "please": (pattern, kind, its option)
_WHOLE = [
    (re.compile(pattern), kind, option)
    for pattern, kind, option in (
        (r"show desktop|minimi[sz]e all windows", "desktop", ""),
        (rf"{_LEVEL} (?P<option>up|down)", "level", ""),
        (rf"turn (?P<option>up|down) {_LEVEL}", "level", ""),
        (rf"turn {_LEVEL} (?P<option>up|down)", "level", ""),
        (rf"(?P<option>increase|decrease) {_LEVEL}", "level", ""),
        (rf"(?:(?:set|turn) {_LEVEL} to|(?P<bare>volume|brightness)) (?P<percent>{_NUM})(?: per ?cent)?", "level", ""),
        (r"(?P<option>mute|unmute|un mute)(?: (?:volume|sound))?", "volume", ""),
        (r"(?P<option>play|pause|resume)", "media", ""),
        (r"(?P<option>stop|play|pause|resume) (?:music|song|video)", "media", ""),
        (r"(?P<option>next|previous) (?:song|track|video)", "media", ""),
        (rf"(?:turn )?{_DARK} (?P<option>on|off)|turn (?P<other>on|off) {_DARK}", "dark_mode", ""),
        (r"(?:turn )?light mode on|turn on light mode", "dark_mode", "off"),
        (rf"(?:turn )?{_DND} (?P<option>on|off)|turn (?P<other>on|off) {_DND}", "quiet", ""),
        *[
            pair
            for radio, kind in ((_WIFI, "wifi"), (_BLUETOOTH, "bluetooth"))
            for pair in (
                (rf"(?:turn|switch) (?P<option>on|off) {radio}", kind, ""),
                (rf"(?:turn|switch) {radio} (?P<option>on|off)", kind, ""),
                (rf"{radio} (?P<option>on|off)", kind, ""),
                (rf"enable {radio}", kind, "on"),
                (rf"disable {radio}", kind, "off"),
            )
        ],
        (r"take (?:a )?screen ?shot", "screenshot", ""),
        (r"lock (?:screen|computer)", "lock", ""),
        (r"what time(?: is|'s|s) it|(?:what(?: is|'s|s)|tell me) time", "time", ""),
        (r"(?:what(?: is|'s|s) (?:date|today'?s date)|what day is it)(?: today)?", "date", ""),
        (r"battery(?: level)?|how much battery(?: is|'s) left", "battery", ""),
        (rf"how much {_DISK}{_HOW_FULL}(?: on (?:dis[ck]|{_PC}))?|dis[ck] space|storage(?: space)?", "disk", ""),
        (rf"how much {_RAM}{_HOW_FULL}|{_RAM} usage", "memory", ""),
        (rf"(?:{_PC}|system) status|how(?: is|'s) {_PC}(?: doing)?", "computer", ""),
        (rf"(?:(?:set|start) )?(?:(?:a|an) )?{_DURATION} timer", "timer", ""),
        (rf"(?:(?:set|start) (?:(?:a|an) )?)?timer (?:(?:for|of) )?{_DURATION}", "timer", ""),
        (r"(?:cancel|stop) (?:all )?timers?", "cancel_timer", ""),
        (r"how much time(?: is|'s)? left(?: on (?:all )?timers?)?", "timer_left", ""),
        (r"(?:(?:what(?: are| is|'re|'s)|show(?: me)?|list|tell me|read(?: me)?) )?(?:all )?reminders"
         r"|what reminders do i have|do i have any reminders", "reminders", ""),
        (rf"{_CANCEL} (?:all (?:of )?)?reminders|{_CANCEL} all (?:of )?reminder", "cancel_reminders", "all"),
        # "the reminder" may be either; the last one added is the less to lose
        (rf"{_CANCEL} (?:last )?reminder", "cancel_reminders", "last"),
    )
]
# commands that name a window; the name keeps its own words
_SIZE = re.compile(r"make (?P<name>.+?) (?P<size>small|smaller|big|bigger|full screen|fullscreen)")
_TILE = re.compile(
    r"(?:put|move) (?P<name>.+?) (?:on to|onto|on|to) (?:(?:the|my) )?(?P<side>left|right)(?: (?:side|half))?"
)
_SWITCH = re.compile(r"(?P<verb>switch|go) to (?P<name>.+)")
_GO = re.compile(r"(?:go|switch) (?P<where>.+)")
# "my" is what tells the notes from an app called Notes
_NOTES = re.compile(r"(?:open|show)(?: me)? my notes?(?: file)?")
_NEXT = re.compile(rf"(?:(?:to|2) )?(?:(?:the|my) )?(?P<option>next|previous) {_SPACE}")


def _words(text: str) -> list[str]:
    return re.sub(r"[^\w']+", " ", text.casefold().replace("’", "'")).split()


def _spoken(text: str) -> tuple[list[str], list[int]]:
    """The words of `text`, and where in it each one starts."""
    words, starts = [], []
    for match in re.finditer(r"[\w'’]+", text):
        found = _words(match[0])
        words += found
        starts += [match.start()] * len(found)
    return words, starts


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


def _number(said: str) -> int:
    """The value of what matched `_NUM`, or "a" or "an"."""
    words = said.split()
    if words[-1] == "hundred":
        return 100
    if said.isdigit():
        return int(said)
    if said in ("a", "an"):
        return 1
    tens = 10 * (2 + TENS.index(words[0])) if words[0] in TENS else 0
    return tens + (UNITS.index(words[-1]) if words[-1] in UNITS else 0)


def _seconds(duration: str) -> int:
    total = 0
    for span in re.finditer(_SPAN, duration):
        *count, unit = span[0].split()
        size = _TIME_UNITS[unit.removesuffix("s")]
        total += size // 2 if count[0] == "half" else _number(" ".join(count)) * size
    return total


def _whole(plain: str) -> Parsed | None:
    """A command that names no app."""
    for pattern, kind, option in _WHOLE:
        if not (match := pattern.fullmatch(plain)):
            continue
        found = match.groupdict()
        option = option or found.get("option") or found.get("other") or ""
        amount = None
        if kind == "level":
            kind = found.get("what") or found["bare"]
        if found.get("percent"):
            amount = _number(found["percent"])
            if amount > 100:
                return None
        if found.get("duration"):
            amount = _seconds(found["duration"])
        return Parsed(kind, option=_SAME_OPTION.get(option, option), amount=amount)
    return None


def _app_name(said: str) -> str:
    name = clean_name(said)
    return name if name in THIS_WINDOW else name.removeprefix("my ")


def _has_place(name: str) -> bool:
    return _split_place(f"to {name}")[1:] != (None, None)


def _workspace(asked: str) -> Parsed | None:
    """"go to second workspace" and the like."""
    if not (match := _GO.fullmatch(asked)):
        return None
    where = match["where"]
    if step := _NEXT.fullmatch(where):
        return Parsed("workspace", option=step["option"])
    over, workspace, display = _split_place(where)
    if not (workspace or display):
        over, workspace, display = _split_place(f"to {where}")  # a lost "to"
    if workspace and not display and not over:
        return Parsed("workspace", workspace=workspace)
    return None


def _switch(asked: str) -> Parsed | None:
    if not (match := _SWITCH.fullmatch(asked)):
        return None
    name = _app_name(match["name"])
    go = match["verb"] == "go"
    if name not in THIS_WINDOW:
        name = name.removesuffix(" window")
    words = name.split()
    if (
        not words or name in THIS_WINDOW or words[0] in ("all", "next", "previous") or name in ("workspace", "work space")
        or EXCLUDING & set(words) or _has_place(name) or (go and name in NOT_APPS)
    ):
        return None
    return Parsed("switch", name, option="go" if go else "")


def _on_a_window(asked: str) -> Parsed | None:
    """Make a window small or big, or put it on one side."""
    if match := _SIZE.fullmatch(asked):
        name = _app_name(match["name"])
        if _has_place(name):
            return None
        return _window_action("shrink" if match["size"].startswith("small") else "maximize", name)
    if match := _TILE.fullmatch(asked):
        name = _app_name(match["name"])
        if name not in THIS_WINDOW:
            name = name.removesuffix(" window")
        words = name.split()
        if words and words[0] != "all" and not EXCLUDING & set(words) and not _has_place(name):
            return Parsed("tile", name, option=match["side"])
    return None


def _command(rest: str) -> Parsed:
    """What was asked for, with the name and "can you" taken off."""
    for pattern, meant in _SOUND_ALIKES:
        rest = pattern.sub(meant, rest)
    asked = re.sub(r"( please| for me)+$", "", rest)
    plain = " ".join(re.sub(r"\b(please|the|my|for me)\b", " ", rest).split())
    if _NOTES.fullmatch(asked):
        return Parsed("open_notes")
    return _whole(plain) or _workspace(asked) or _switch(asked) or _on_a_window(asked) or _app_command(rest)


def _app_command(rest: str) -> Parsed:
    """Open, move, close, minimize, maximize and restore."""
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


def _is_free(said: str) -> bool:
    """Whether a note or a reminder is asked for: what follows belongs to it, names and all."""
    return note_text(said) is not None or asks_for_reminder(said)


def _is_command(words: list[str], said: str) -> bool:
    rest = _request(words)
    return _verb(rest.partition(" ")[0]) in ALL_VERBS or _asked(words, said).kind not in ("other", "only_wake")


def _after_name(text: str) -> tuple[list[str], str]:
    """The words after SARAH's name, and the same part of `text` as it stands."""
    words, starts = _spoken(text)

    def said(i: int) -> str:
        return text[starts[i] :] if i < len(words) else ""

    heard_name = [i for i, word in enumerate(words) if word in WAKE_NAMES]
    if not heard_name:
        return words, text
    start = next((i for i in heard_name if _is_free(said(i + 1))), None)
    if start is None:
        # the last name that a command follows: "Sarah open Sarah Settings" has two
        start = next((i for i in reversed(heard_name) if _is_command(words[i + 1 :], said(i + 1))), heard_name[-1])
    return words[start + 1 :], said(start + 1)


def _asked(words: list[str], said: str) -> Parsed:
    """What the words after the name ask for. `said` is that part as it was written."""
    rest = _request(words)
    if rest in ("", "hey"):
        return Parsed("only_wake")
    if (note := note_text(said)) is not None:
        return Parsed("note", note)
    if asks_for_reminder(said):
        return Parsed("reminder", said=said)
    command = _command(rest)
    if command.kind == "other":
        asked = re.sub(r"(?:\s+(?:please|for me)\b\W*)+$", "", said, flags=re.IGNORECASE)
        if answer(asked) is not None:
            return Parsed("sum", said=asked)
    return command


def is_dropped_note(text: str) -> bool:
    """Whether what was said in place of a note takes the request back. Only as the whole of it."""
    words = _words(text)
    if words[:1] == ["hey"]:
        words = words[1:]
    if words[:1] and words[0] in WAKE_NAMES:
        words = words[1:]
    return _plain(words) in ("never mind", "nevermind", "cancel")


def parse(text: str) -> Parsed:
    return _asked(*_after_name(text))


def _plain(words: list[str]) -> str:
    """One way of writing a phrase: "please", "can you" and the like are left out."""
    said = re.sub(r"(?:(?:^| )(?:please|for me))+$", "", _request(words))
    return "" if said == "hey" else said


MAX_TEACH = 200  # characters of heard text taken for teaching; a command is far shorter


def phrase(text: str) -> str:
    """What was heard after the name, as corrections compare it."""
    return _plain(_after_name(text)[0])


class Refused(ValueError):
    """Why a correction may not be taught. The message is for SARAH Settings."""


def is_command(command: Parsed, is_app: Callable[[str], bool]) -> bool:
    """Whether SARAH does anything about it. "Go to" something that is no app is talk."""
    if command.kind == "switch" and command.option == "go":
        return is_settings_request(command.name) or is_app(command.name)
    return command.kind not in ("other", "only_wake")


def check_harmless(kinds: set[str]) -> None:
    """`Refused` if commands of these kinds would lose something when a phrase is misheard."""
    if "close" in kinds:
        raise Refused("A correction can never close an app, as a misheard close can lose work.")
    if "cancel_reminders" in kinds:
        raise Refused("A correction can never cancel reminders, as a misheard one would lose them.")


def correction(heard: str, understand: str, is_app: Callable[[str], bool]) -> tuple[str, str, Parsed]:
    """The rule for what may be taught, checked when saving and again when used.

    The phrase to watch for, the words to understand instead and their command, or `Refused`.
    """
    said = phrase(heard)
    if not said:
        raise Refused("Type what SARAH hears.")
    if is_command(parse(heard), is_app):
        raise Refused("SARAH already understands that.")
    words, starts = _spoken(understand)
    # only a name in front is dropped: "open Sarah settings" keeps the one inside
    named = 2 if words[:1] == ["hey"] and words[1:] and words[1] in WAKE_NAMES else 1 if words[:1] and words[0] in WAKE_NAMES else 0
    meant = _plain(words[named:])
    if not meant:
        raise Refused("Type the command to understand, such as “next song”.")
    written = understand[starts[named] :]
    command = _asked(words[named:], written)
    if command.kind in ("note", "reminder", "sum"):
        meant = " ".join(written.split())  # its capitals, decimal points and signs are part of it
    if not is_command(command, is_app):
        raise Refused(f"“{meant}” is not a command. Type one as you would say it, such as “next song”.")
    check_harmless({command.kind})
    return said, meant, command
